"""Zentrale Pfad-Konstanten.

Alle anderen Module importieren Pfade NUR von hier. Dadurch ist ein Umzug der
Datenordner eine Aenderung an genau einer Stelle.
"""

from pathlib import Path

# Vom Ort DIESER Datei aus hochrechnen, nicht vom Arbeitsverzeichnis:
# so stimmen die Pfade unabhaengig davon, von wo aus Python gestartet wurde.
# paths.py liegt in config/ -> ein .parent ist config/, zwei sind der Projekt-Root.
ROOT = Path(__file__).resolve().parent.parent

RAW_DIR = ROOT / "raw"
PROCESSED_DIR = ROOT / "processed"
MANIFEST_PATH = ROOT / "manifest.csv"
# Ausgaben eines Backtests (Trade-Log, Event-Log). Jederzeit per main_CVD.py bzw.
# main_mean_reg.py neu erzeugbar, deshalb nicht in git -- anders als raw/ keine Quelle
# der Wahrheit.
RESULTS_DIR = ROOT / "results"


def processed_path(symbol: str, year: int, month: int, kind: str) -> Path:
    # kind = "trades", "1min" oder "1h" (Yahoo). Hier statt im cleaner, weil cleaner (schreibt)
    # UND loader (liest) denselben Namen brauchen. Die Bar-Groesse steht im
    # Dateinamen, damit nie zwei Aufloesungen still vermischt werden.
    return PROCESSED_DIR / f"{symbol}-{year}-{month:02d}_{kind}.parquet"
