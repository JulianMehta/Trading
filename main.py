"""Einstieg: verdrahtet Daten + Strategie + Engine (+ spaeter analytics).

Aufruf aus dem Projekt-Root:  python main.py
"""

from data.loader import load_bars
from data.processor import add_cvd
from engine.engine import run_backtest

SYMBOL = "BTCUSDT"
MONTHS = [(2026, 7), (2026, 8)]


def no_signal(bar):
    # Platzhalter, bis es in Schritt 5 eine echte Strategie gibt.
    return None


if __name__ == "__main__":
    bars = load_bars(SYMBOL, MONTHS)
    bars = add_cvd(bars)
    fills = run_backtest(bars, no_signal)
    print(f"{len(bars):,} Bars durchlaufen, {len(fills)} Fills.")
