"""Features zur LAUFZEIT aus den Bars berechnen (nie in Dateien cachen).

Regeln fuer jede Funktion hier:
1. Gibt eine KOPIE zurueck -- die uebergebenen Bars bleiben unveraendert.
2. KEIN Lookahead: der Wert in Bar i darf nur Bars bis einschliesslich i benutzen.
   Verboten sind z.B. .max()/.mean() ueber die ganze Spalte oder .shift(-1).
"""

import pandas as pd


def add_delta(bars: pd.DataFrame) -> pd.DataFrame:
    # copy(): sonst wuerde die neue Spalte auch im DataFrame des Aufrufers landen.
    bars = bars.copy()
    # > 0: aggressive Kaeufer ueberwiegen in dieser Minute (Kaufdruck), < 0: Verkaufsdruck.
    bars["delta"] = bars["buy_volume"] - bars["sell_volume"]
    return bars


def add_cvd(bars: pd.DataFrame) -> pd.DataFrame:
    bars = add_delta(bars)
    # Taeglicher Reset um 00:00 UTC: pro Tag gruppieren, innerhalb jedes Tages
    # laufend aufsummieren. Dadurch haengt der CVD-Wert nicht davon ab, mit welchem
    # Monat man zu laden beginnt -- nur davon, wie der aktuelle Tag bisher lief.
    # cumsum summiert nur nach hinten -> kein Blick in die Zukunft.
    day = bars["timestamp"].dt.floor("D")
    bars["cvd"] = bars.groupby(day)["delta"].cumsum()
    return bars
