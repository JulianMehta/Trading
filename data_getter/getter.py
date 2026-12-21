"""Download der Binance-aggTrades-ZIPs nach raw/ -- mit Integritaetskette.

Vier Eigenschaften (siehe CLAUDE.md):
1. Checksum:     SHA256 der ZIP muss zur .CHECKSUM von Binance passen.
2. Atomic write: erst in `.part` laden, erst nach bestandener Pruefung umbenennen.
                 -> Eine .zip OHNE `.part` im Namen ist garantiert vollstaendig.
3. Idempotent:   liegt eine gueltige ZIP schon da, wird sie uebersprungen.
4. Manifest:     jeder erfolgreiche Download bekommt eine Zeile in manifest.csv.

Aufruf aus dem Projekt-Root:  python -m data_getter.getter
(`-m`, damit Python den Projekt-Root kennt und `config.paths` importieren kann.)
"""

import csv
import hashlib
from datetime import datetime, timezone
from pathlib import Path

import requests

from config.paths import MANIFEST_PATH, RAW_DIR

BASE_URL = "https://data.binance.vision/data/spot/monthly/aggTrades"

# 1 MB pro Lese-/Schreibschritt: gross genug, dass es schnell geht,
# klein genug, dass nie die ganze ZIP im Arbeitsspeicher liegt.
CHUNK_SIZE = 1024 * 1024


def file_name(symbol: str, year: int, month: int) -> str:
    # URL und lokaler Pfad nutzen beide diesen Namen -> er darf nur hier entstehen.
    # :02d fuellt mit fuehrender Null auf (8 -> "08"), so wie Binance es erwartet.
    return f"{symbol}-aggTrades-{year}-{month:02d}.zip"


def build_urls(symbol: str, year: int, month: int) -> tuple[str, str]:
    zip_url = f"{BASE_URL}/{symbol}/{file_name(symbol, year, month)}"
    checksum_url = zip_url + ".CHECKSUM"
    return zip_url, checksum_url


def sha256_of_file(path: Path) -> str:
    hasher = hashlib.sha256()
    # "rb" = Bytes lesen, nicht Text: der Hash ist ueber die rohen Bytes definiert.
    with open(path, "rb") as f:
        while True:
            chunk = f.read(CHUNK_SIZE)
            if not chunk:  # leeres Stueck = Dateiende erreicht
                break
            # update() fuettert den Hash schrittweise -- das Ergebnis ist
            # identisch zu "alles auf einmal", aber ohne 358 MB im Speicher.
            hasher.update(chunk)
    return hasher.hexdigest()


def read_expected_checksum(checksum_path: Path) -> str:
    # Inhalt sieht so aus: "b9a69f...1ce  BTCUSDT-aggTrades-2026-08.zip"
    # split() trennt an Leerzeichen; das erste Stueck ist der Hash.
    return checksum_path.read_text().split()[0]


def is_valid(zip_path: Path, checksum_path: Path) -> bool:
    # Existenz allein reicht nicht: eine Datei kann da sein und trotzdem kaputt.
    if not zip_path.exists() or not checksum_path.exists():
        return False
    return sha256_of_file(zip_path) == read_expected_checksum(checksum_path)


def download_file(url: str, target: Path) -> None:
    # stream=True: requests laedt NICHT alles sofort in den Speicher, sondern
    # wir holen die Daten stueckweise ab (iter_content unten).
    # timeout: ohne ihn kann ein haengender Server das Skript ewig blockieren.
    with requests.get(url, stream=True, timeout=30) as response:
        # Bei 404/500 lieber laut abbrechen, als eine Fehlerseite als Datei zu speichern.
        response.raise_for_status()
        with open(target, "wb") as f:
            for chunk in response.iter_content(chunk_size=CHUNK_SIZE):
                f.write(chunk)


def append_to_manifest(symbol: str, year: int, month: int,
                       sha256: str, size_bytes: int) -> None:
    # Kopfzeile nur, wenn die Datei fehlt ODER leer ist (manifest.csv existiert
    # anfangs schon mit 0 Byte -- exists() allein wuerde die Kopfzeile verschlucken).
    needs_header = not MANIFEST_PATH.exists() or MANIFEST_PATH.stat().st_size == 0

    # "a" = append: anhaengen statt ueberschreiben -- das Manifest ist ein Logbuch.
    # newline="" verhindert, dass das csv-Modul Leerzeilen zwischen die Zeilen setzt.
    with open(MANIFEST_PATH, "a", newline="") as f:
        writer = csv.writer(f)
        if needs_header:
            writer.writerow(["symbol", "month", "sha256", "size_bytes", "downloaded_at", "rows"])
        # UTC, damit die Zeit eindeutig ist -- egal in welcher Zeitzone der Rechner steht.
        downloaded_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        # rows bleibt leer: die Zeilenzahl kennt erst der cleaner, er traegt sie nach.
        writer.writerow([symbol, f"{year}-{month:02d}", sha256, size_bytes, downloaded_at, ""])


def download_month(symbol: str, year: int, month: int) -> None:
    # Binance hat die Zeitstempel der Spot-Daten zum 01.01.2025 von Millisekunden auf
    # Mikrosekunden umgestellt (README von binance-public-data). Der cleaner versteht nur
    # Mikrosekunden -> aeltere Monate hier abweisen, BEVOR 360 MB umsonst geladen werden.
    if year < 2025:
        raise ValueError(
            f"{symbol} {year}-{month:02d}: Binance-Daten vor 2025 haben Millisekunden-Zeitstempel "
            "-- in dieser Version nicht unterstuetzt (erst ab 2025-01)."
        )
    name = file_name(symbol, year, month)
    zip_path = RAW_DIR / name
    checksum_path = RAW_DIR / (name + ".CHECKSUM")
    part_path = RAW_DIR / (name + ".part")
    zip_url, checksum_url = build_urls(symbol, year, month)

    # Idempotenz: bereits gueltig -> nichts tun. Kostet ein Nachrechnen des
    # Hashes (~1 s), ist dafuer aber ehrlich statt blind der Existenz zu trauen.
    if is_valid(zip_path, checksum_path):
        print(f"[skip] {name} ist schon vorhanden und gueltig.")
        return

    print(f"[load] {name} ...")
    download_file(checksum_url, checksum_path)
    # Eine eventuelle alte .part-Leiche (abgebrochener Lauf) wird hier einfach
    # ueberschrieben, weil open(..., "wb") die Datei neu beginnt.
    download_file(zip_url, part_path)

    actual = sha256_of_file(part_path)
    expected = read_expected_checksum(checksum_path)
    if actual != expected:
        # Kaputte Daten nie liegen lassen und nie still weitermachen.
        part_path.unlink()
        raise ValueError(
            f"Checksum passt nicht fuer {name}:\n"
            f"  erwartet: {expected}\n"
            f"  erhalten: {actual}"
        )

    # Erst JETZT bekommt die Datei ihren echten Namen. rename() innerhalb
    # desselben Ordners ist ein einziger Schritt -- es gibt keinen Moment,
    # in dem eine halbe .zip existiert.
    part_path.rename(zip_path)
    append_to_manifest(symbol, year, month, actual, zip_path.stat().st_size)
    print(f"[ok]   {name} verifiziert und gespeichert.")


if __name__ == "__main__":
    SYMBOL = "BTCUSDT"
    # (Jahr, Monat)-Paare statt Text wie "2026-08": Zahlen kann man spaeter
    # leicht in Schleifen erzeugen, Text muesste man erst zerlegen.
    MONTHS = [(2026, 7), (2026, 8)]

    for year, month in MONTHS:
        download_month(SYMBOL, year, month)
