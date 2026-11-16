"""Gemeinsame Test-Daten. pytest findet diese Datei von selbst und stellt die Funktionen
unten (Fixtures) jedem Test bereit, der ihren Namen als Parameter nennt.

Aufruf aus dem Projekt-Root:  python -m pytest tests -v
"""

import pytest

from config.paths import processed_path
from data.loader import load_bars

BTC_MONTHS = [(2026, 7), (2026, 8)]
AAPL_MONTHS = [(2025, 11), (2025, 12)] + [(2026, month) for month in range(1, 11)]


def load_or_skip(symbol, months, bar_size):
    # processed/ liegt nicht in git. Fehlen die Daten, soll der Test "uebersprungen" melden
    # und nicht "rot" -- rot heisst: der CODE ist kaputt.
    if not all(processed_path(symbol, year, month, bar_size).exists() for year, month in months):
        pytest.skip(f"processed-Daten fuer {symbol} fehlen (erst getter + cleaner laufen lassen)")
    return load_bars(symbol, months, bar_size)


# scope="session": nur EINMAL pro Testlauf laden, nicht fuer jeden Test neu.
# Tests duerfen diese DataFrames deshalb nie veraendern (processor-Funktionen kopieren ohnehin).
@pytest.fixture(scope="session")
def btc_bars():
    return load_or_skip("BTCUSDT", BTC_MONTHS, "1min")


@pytest.fixture(scope="session")
def aapl_bars():
    return load_or_skip("AAPL", AAPL_MONTHS, "1h")
