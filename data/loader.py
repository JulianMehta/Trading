"""processed/-Parquets -> EIN DataFrame fuer die Engine.

Bewusst "stumpf": laden, pruefen, zusammenkleben -- sonst nichts. Keine Features
(CVD, Delta ...), keine Filter. Die gehoeren in processor.py, weil sie
strategie-spezifisch sind; der Loader soll sich dagegen praktisch nie aendern.
"""

import pandas as pd

from config.paths import processed_path


def load_bars(symbol: str, months: list[tuple[int, int]], bar_size: str = "1min") -> pd.DataFrame:
    # bar_size steht im Dateinamen ("1min" BTC, "1h" Yahoo) -> ein Aufruf laedt immer nur
    # EINE Aufloesung; gemischte Bars kann es so nicht geben.
    # Erst ALLE Pfade pruefen, dann lesen: fehlt der dritte von drei Monaten,
    # soll das sofort auffallen und nicht erst nach dem Lesen der ersten beiden.
    paths = [processed_path(symbol, year, month, bar_size) for year, month in months]
    for path in paths:
        if not path.exists():
            raise FileNotFoundError(
                f"{path.name} fehlt -- erst getter und cleaner fuer diesen Monat laufen lassen."
            )

    # concat klebt die Monats-Tabellen untereinander. ignore_index=True nummeriert
    # die Zeilen neu durch (0, 1, 2 ...); sonst gaebe es jede Zeilennummer doppelt,
    # weil jeder Monat fuer sich bei 0 beginnt.
    bars = pd.concat([pd.read_parquet(path) for path in paths], ignore_index=True)

    # "Streng" aufsteigend = jede Minute spaeter als die vorige, keine doppelt.
    # Faengt falsche Reihenfolge ([(2026, 8), (2026, 7)]) und doppelte Monate ab --
    # beides liesse die Engine sonst still in der Zeit zurueckspringen (Lookahead).
    if not bars["timestamp"].is_monotonic_increasing or bars["timestamp"].duplicated().any():
        raise ValueError(
            "Bars nicht streng zeitlich aufsteigend -- Monate in falscher Reihenfolge oder doppelt?"
        )

    return bars
