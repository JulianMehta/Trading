"""raw-ZIP -> kanonische Parquet-Dateien in processed/.

Pro Monat entstehen ZWEI Dateien:
1. <SYMBOL>-<YYYY>-<MM>_trades.parquet  jeder aggTrade, kanonisches Schema (s. TRADES_SCHEMA)
2. <SYMBOL>-<YYYY>-<MM>_1min.parquet    1-Minuten-Bars, daraus gebildet

Yahoo (Aktien, clean_yahoo_bars) liefert schon fertige Bars -> pro Monat nur EINE Datei
<SYMBOL>-<YYYY>-<MM>_1h.parquet, ohne Trade-Ebene.

Dieselben Regeln wie im Getter: erst in `.part` schreiben, dann umbenennen (atomic),
und fertige Monate ueberspringen (idempotent).

Aufruf aus dem Projekt-Root:  python -m data_getter.cleaner
"""

import csv
from pathlib import Path

import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from config.paths import MANIFEST_PATH, PROCESSED_DIR, RAW_DIR, processed_path
from data_getter.getter import file_name, is_valid
from data_getter.yahoo_getter import raw_name

# Die Binance-CSV hat KEINE Kopfzeile -> wir vergeben die Namen selbst,
# in genau der Reihenfolge, in der die Spalten in der Datei stehen.
RAW_COLUMNS = ["aggTradeId", "price", "qty", "firstId", "lastId",
               "timestamp", "isBuyerMaker", "isBestMatch"]

# Typen gleich beim Lesen festlegen: sonst muss pandas jede Spalte erst
# erraten, und Raten kann in einem Chunk anders ausfallen als im naechsten.
# Nur die hier genannten Spalten werden gelesen (aggTradeId, isBestMatch nicht).
RAW_DTYPES = {
    "price": "float64",
    "qty": "float64",
    "firstId": "int64",
    "lastId": "int64",
    "timestamp": "int64",
    "isBuyerMaker": "bool",
}

# Das kanonische Trade-Format -- anbieter-neutral. Ein spaeterer Databento-cleaner
# muss in GENAU dieses Schema uebersetzen. Explizit statt "was pandas gerade liefert",
# damit jede Abweichung beim Schreiben als Fehler auffaellt.
TRADES_SCHEMA = pa.schema([
    ("timestamp", pa.timestamp("us", tz="UTC")),
    ("price", pa.float64()),
    ("qty", pa.float64()),
    ("buyer_is_aggressor", pa.bool_()),
    ("n_trades", pa.int64()),
])

# 1 Mio. Zeilen pro Stueck: ~24 Stuecke pro Monat, jedes nur einige 10 MB im Speicher.
CHUNK_ROWS = 1_000_000


# Unter dieser Zahl sind es Millisekunden, keine Mikrosekunden: 2025 in Mikrosekunden seit
# 1970 ~ 1,7 * 10**15, in Millisekunden ~ 1,7 * 10**12. Die Grenze liegt sicher dazwischen.
MIN_MICROSECONDS = 10**15


def clean_chunk(raw: pd.DataFrame) -> pd.DataFrame:
    # Binance-Dateien vor 2025 zaehlen in Millisekunden (s. getter.download_month). Mit
    # unit="us" gelesen landeten sie still im Januar 1970 -- die Zeit liefe trotzdem
    # aufsteigend, keine andere Pruefung wuerde anschlagen. Deshalb hier laut abbrechen.
    if raw["timestamp"].min() < MIN_MICROSECONDS:
        raise ValueError(
            "Zeitstempel in Millisekunden statt Mikrosekunden -- Binance-Daten vor 2025 "
            "werden in dieser Version nicht unterstuetzt."
        )
    return pd.DataFrame({
        # Binance liefert Mikrosekunden seit 1970 -- ohne unit="us" kaeme ein falsches Datum.
        "timestamp": pd.to_datetime(raw["timestamp"], unit="us", utc=True),
        "price": raw["price"],
        "qty": raw["qty"],
        # Die EINZIGE Stelle, an der die verdrehte Binance-Logik umgedreht wird.
        # ~ ist "nicht" fuer eine ganze Spalte (True <-> False).
        "buyer_is_aggressor": ~raw["isBuyerMaker"],
        # Ein aggTrade fasst die Trades firstId..lastId zusammen (beide inklusive).
        "n_trades": raw["lastId"] - raw["firstId"] + 1,
    })


def check_sorted(trades: pd.DataFrame, previous_last) -> None:
    # Wir koennen stueckweise nicht sortieren, also pruefen wir: innerhalb des
    # Stuecks UND an der Grenze zum vorherigen Stueck darf die Zeit nie zurueckspringen.
    # Gleiche Zeitstempel sind erlaubt (mehrere Trades in derselben Mikrosekunde).
    if not trades["timestamp"].is_monotonic_increasing:
        raise ValueError("Zeitstempel innerhalb eines Stuecks nicht aufsteigend.")
    if previous_last is not None and trades["timestamp"].iloc[0] < previous_last:
        raise ValueError("Zeitstempel springt an einer Stueck-Grenze zurueck.")


def write_trades_parquet(zip_path: Path, target: Path,
                         max_rows: int | None = None) -> int:
    # max_rows: nur zum Testen (z.B. 3 Mio. Zeilen statt ~24 Mio.). None = alles.
    # Gibt die Anzahl geschriebener Zeilen zurueck (fuers Manifest).
    #
    # pandas erkennt an der Endung .zip selbst, dass es entpacken muss -- und
    # tut das beim Lesen im Speicher, ohne eine CSV auf die Platte zu legen.
    # Mit chunksize liefert read_csv kein DataFrame, sondern einen "Reader",
    # aus dem die for-Schleife unten Stueck fuer Stueck abholt.
    reader = pd.read_csv(
        zip_path,
        header=None,
        names=RAW_COLUMNS,
        usecols=list(RAW_DTYPES),
        dtype=RAW_DTYPES,
        chunksize=CHUNK_ROWS,
        nrows=max_rows,
    )

    rows = 0
    previous_last = None
    # ParquetWriter haelt die Datei offen, damit wir Stueck fuer Stueck anhaengen
    # koennen. Das "with" schliesst sie am Ende sauber -- erst dann ist das Parquet
    # gueltig (die Datei-Beschreibung wird beim Schliessen ans Ende geschrieben).
    with pq.ParquetWriter(target, TRADES_SCHEMA) as writer:
        for raw in reader:
            trades = clean_chunk(raw)
            check_sorted(trades, previous_last)
            previous_last = trades["timestamp"].iloc[-1]

            # preserve_index=False: der pandas-Zeilenindex (0, 1, 2, ...) ist keine Datenspalte.
            writer.write_table(pa.Table.from_pandas(trades, schema=TRADES_SCHEMA,
                                                    preserve_index=False))
            rows += len(trades)
            print(f"       {rows:>12,} Zeilen geschrieben")
    return rows


def build_bars(trades_path: Path) -> pd.DataFrame:
    # Das fertige Trade-Parquet komplett lesen (~1 GB RAM): eine Minute kann ueber
    # die Grenze zweier Stuecke laufen -- pro Stueck gebildet, wuerde sie zerschnitten.
    trades = pd.read_parquet(trades_path)

    # Volumen nach Seite trennen: .where(bedingung, 0.0) behaelt qty, wo die
    # Bedingung wahr ist, und setzt sonst 0 -- danach reicht pro Minute ein sum().
    trades["buy_qty"] = trades["qty"].where(trades["buyer_is_aggressor"], 0.0)
    trades["sell_qty"] = trades["qty"].where(~trades["buyer_is_aggressor"], 0.0)

    # Jeden Zeitstempel auf den Beginn seiner Minute abrunden (12:03:47 -> 12:03:00)
    # und danach gruppieren -- wie GROUP BY in SQL. Minuten ohne Trades entstehen
    # dabei gar nicht erst (so wie in CLAUDE.md festgelegt).
    minute = trades["timestamp"].dt.floor("min")

    # Laufendes Delta INNERHALB jeder Minute (startet in jeder Minute bei 0).
    # Sein Maximum/Minimum sind die "Wicks" der CVD-Kerze -- aus den fertigen Bars
    # waeren sie nicht mehr rekonstruierbar, deshalb hier, wo es jeden Trade gibt.
    signed_qty = trades["buy_qty"] - trades["sell_qty"]
    trades["running_delta"] = signed_qty.groupby(minute).cumsum()

    bars = trades.groupby(minute).agg(
        # first/last haengen an der Reihenfolge -- die ist durch check_sorted garantiert.
        open=("price", "first"),
        high=("price", "max"),
        low=("price", "min"),
        close=("price", "last"),
        volume=("qty", "sum"),
        buy_volume=("buy_qty", "sum"),
        sell_volume=("sell_qty", "sum"),
        trades=("n_trades", "sum"),
        delta_high=("running_delta", "max"),
        delta_low=("running_delta", "min"),
    )
    # Der Startpunkt 0 gehoert zur Kerze wie das open zum Preis: laeuft das Delta
    # nur nach unten, ist der hoechste Punkt trotzdem 0 (und umgekehrt).
    bars["delta_high"] = bars["delta_high"].clip(lower=0.0)
    bars["delta_low"] = bars["delta_low"].clip(upper=0.0)
    # Nach groupby ist die Minute der Index -- zurueck in eine normale Spalte.
    return bars.reset_index()


def set_manifest_rows(symbol: str, year: int, month: int, rows: int) -> None:
    # CSV-Dateien kann man nicht "in der Mitte" aendern: ganz lesen, eine Zelle
    # setzen, ganz neu schreiben. DictReader liefert jede Zeile als {spalte: wert}.
    with open(MANIFEST_PATH, newline="") as f:
        reader = csv.DictReader(f)
        header = reader.fieldnames
        entries = list(reader)

    month_text = f"{year}-{month:02d}"
    found = False
    for entry in entries:
        if entry["symbol"] == symbol and entry["month"] == month_text:
            entry["rows"] = rows
            found = True
    if not found:
        raise ValueError(f"{symbol} {month_text} fehlt im Manifest -- erst den Getter laufen lassen.")

    # Auch hier atomic: ein Absturz mitten im Schreiben darf das Manifest nicht zerstoeren.
    part = MANIFEST_PATH.with_name(MANIFEST_PATH.name + ".part")
    with open(part, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=header)
        writer.writeheader()
        writer.writerows(entries)
    part.rename(MANIFEST_PATH)


def clean_month(symbol: str, year: int, month: int) -> None:
    name = file_name(symbol, year, month)
    zip_path = RAW_DIR / name
    checksum_path = RAW_DIR / (name + ".CHECKSUM")
    trades_path = processed_path(symbol, year, month, "trades")
    bars_path = processed_path(symbol, year, month, "1min")

    # Idempotenz: nur wenn BEIDE Dateien da sind, ist der Monat fertig. Fehlt eine,
    # wird alles neu gebaut -- einfacher als Sonderfaelle, kostet nur etwas Zeit.
    if trades_path.exists() and bars_path.exists():
        print(f"[skip] {symbol} {year}-{month:02d} ist schon verarbeitet.")
        return

    # Nie aus einer ungeprueften oder beschaedigten ZIP etwas bauen.
    if not is_valid(zip_path, checksum_path):
        raise FileNotFoundError(f"{name} fehlt oder ist ungueltig -- erst den Getter laufen lassen.")

    PROCESSED_DIR.mkdir(exist_ok=True)

    print(f"[parse] {name} -> {trades_path.name}")
    trades_part = trades_path.with_name(trades_path.name + ".part")
    rows = write_trades_parquet(zip_path, trades_part)
    trades_part.rename(trades_path)

    print(f"[bars]  {bars_path.name}")
    bars = build_bars(trades_path)
    bars_part = bars_path.with_name(bars_path.name + ".part")
    bars.to_parquet(bars_part, index=False)
    bars_part.rename(bars_path)

    set_manifest_rows(symbol, year, month, rows)
    print(f"[ok]    {rows:,} Trades -> {len(bars):,} Bars.")


def clean_yahoo_bars(raw_path: Path, symbol: str, bar_size: str) -> None:
    # Nur ein TEIL des Bar-Schemas: Yahoo kennt die Aggressor-Seite nicht -> kein
    # buy/sell_volume, kein Delta. Braucht eine Strategie solche Spalten, meldet das der
    # Column-Contract der Engine, statt still mit falschen Werten zu rechnen.
    raw = pd.read_csv(raw_path)
    bars = pd.DataFrame({
        # Yahoo schreibt NY-Zeit mit Offset (-05:00 Winter, -04:00 Sommer). utc=True rechnet
        # beide auf UTC um; as_unit("us") = dieselbe Aufloesung wie die BTC-Bars.
        "timestamp": pd.to_datetime(raw["Datetime"], utc=True).dt.as_unit("us"),
        # Yahoo speichert Preise als float32 (~7 Stellen): 270.4200134 ist 270.42. Auf
        # 4 Stellen gerundet ist das Rauschen weg, echte Sub-Cent-Preise (266.6599) bleiben.
        "open": raw["Open"].round(4),
        "high": raw["High"].round(4),
        "low": raw["Low"].round(4),
        "close": raw["Close"].round(4),
        "volume": raw["Volume"].astype("float64"),  # float wie bei BTC (dort Bruchteile)
    })
    # Dieselbe Pruefung wie load_bars: die Zeit darf nie zurueck oder auf der Stelle laufen.
    if not bars["timestamp"].is_monotonic_increasing or bars["timestamp"].duplicated().any():
        raise ValueError(f"{raw_path.name}: Zeitstempel nicht streng aufsteigend.")

    PROCESSED_DIR.mkdir(exist_ok=True)
    # Je Monat eine Datei wie bei BTC -> load_bars laedt sie ohne Sonderfall. Der UTC-Monat
    # ist hier auch der NY-Monat: die Sitzung liegt ganz innerhalb eines UTC-Tages.
    timestamps = bars["timestamp"]
    for (year, month), month_bars in bars.groupby([timestamps.dt.year, timestamps.dt.month]):
        path = processed_path(symbol, year, month, bar_size)
        if path.exists():
            print(f"[skip] {path.name} ist schon verarbeitet.")
            continue
        part = path.with_name(path.name + ".part")
        month_bars.to_parquet(part, index=False)
        part.rename(path)
        print(f"[ok]    {path.name}: {len(month_bars):,} Bars.")


if __name__ == "__main__":
    SYMBOL = "BTCUSDT"
    MONTHS = [(2026, 7), (2026, 8)]

    for year, month in MONTHS:
        clean_month(SYMBOL, year, month)

    # Aktien von Yahoo: EINE raw-CSV fuer den ganzen Zeitraum (s. yahoo_getter.py).
    # Optional: wer nur BTC will, hat diese Datei nicht -> Hinweis statt Absturz.
    yahoo_raw = RAW_DIR / raw_name("AAPL", "2025-11-01", "2026-11-01", "1h")
    if yahoo_raw.exists():
        clean_yahoo_bars(yahoo_raw, "AAPL", "1h")
    else:
        print(f"[skip] {yahoo_raw.name} fehlt -- fuer AAPL erst python -m data_getter.yahoo_getter laufen lassen.")
