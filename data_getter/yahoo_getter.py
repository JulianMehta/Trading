"""Download von Aktien-Bars bei Yahoo Finance nach raw/ (ueber die Bibliothek yfinance).

Anders als Binance bietet Yahoo keine Rohdateien mit Checksumme an, sondern fertige Bars
ueber eine Schnittstelle. Wir speichern sie EINMAL so, wie yfinance sie liefert, als CSV in
raw/: Yahoo korrigiert alte Daten gelegentlich -- ein spaeterer Download koennte andere
Zahlen bringen. Die Datei in raw/ friert ein, worauf getestet wurde.

Von den vier Eigenschaften aus getter.py gelten hier zwei: atomic write und idempotent.
(Checksum: Yahoo liefert keine. Manifest: ist auf die Binance-Monats-ZIPs zugeschnitten.)

Aufruf aus dem Projekt-Root:  python -m data_getter.yahoo_getter
"""

from pathlib import Path

import yfinance as yf

from config.paths import RAW_DIR


def raw_name(symbol: str, start: str, end: str, interval: str) -> str:
    # Getter (schreibt) und cleaner (liest) brauchen denselben Namen -> er entsteht nur hier.
    # end ist EXKLUSIV wie bei yfinance: bis "2026-11-01" = einschliesslich 31.10.
    return f"{symbol}-yahoo-{interval}-{start}_{end}.csv"


def download_yahoo_bars(symbol: str, start: str, end: str, interval: str) -> Path:
    path = RAW_DIR / raw_name(symbol, start, end, interval)
    # Idempotent: ein zweiter Download wuerde die eingefrorenen Daten nur still ersetzen.
    if path.exists():
        print(f"[skip] {path.name} ist schon vorhanden.")
        return path

    print(f"[load] {path.name} ...")
    # auto_adjust=False: echte gehandelte Preise. Mit True rechnet Yahoo spaetere Dividenden
    # in alte Kurse hinein -> Preise, zu denen nie jemand gehandelt hat.
    # prepost=False: nur die regulaere Sitzung 9:30-16:00 NY, kein Vor-/Nachboersenhandel.
    bars = yf.Ticker(symbol).history(start=start, end=end, interval=interval,
                                     auto_adjust=False, prepost=False)
    # yfinance meldet manche Fehler nur als Text und gibt eine leere Tabelle zurueck ->
    # laut abbrechen statt eine leere Datei als "die Wahrheit" abzulegen.
    if bars.empty:
        raise ValueError(f"Yahoo lieferte keine Daten fuer {symbol} {start}..{end} ({interval}).")

    part = path.with_name(path.name + ".part")
    bars.to_csv(part)
    part.rename(path)
    print(f"[ok]   {len(bars):,} Bars gespeichert.")
    return path


if __name__ == "__main__":
    SYMBOL = "AAPL"
    # Yahoo gibt 1-Minuten-Bars nur fuer ~7 Tage her, 1h-Bars fuer 730 Tage -> fuer ein
    # ganzes Jahr ist 1h die feinste Aufloesung.
    INTERVAL = "1h"
    START, END = "2025-11-01", "2026-11-01"

    download_yahoo_bars(SYMBOL, START, END, INTERVAL)
