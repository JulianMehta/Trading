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


def add_cvd_wicks(bars: pd.DataFrame) -> pd.DataFrame:
    # delta_high/low zaehlen ab 0 (Minutenstart) -> hier auf absolute CVD-Hoehe setzen,
    # damit man sie mit dem CVD-Level eines Swings vergleichen kann.
    bars = add_cvd(bars)
    # Nicht cvd.shift(1): in der ersten Minute eines Tages laege das am Vortags-CVD,
    # richtig ist aber 0 (Reset). cvd - delta ergibt dort automatisch 0.
    bars["cvd_open"] = bars["cvd"] - bars["delta"]
    bars["cvd_high"] = bars["cvd_open"] + bars["delta_high"]
    bars["cvd_low"] = bars["cvd_open"] + bars["delta_low"]
    return bars


def add_ny_time(bars: pd.DataFrame) -> pd.DataFrame:
    bars = bars.copy()
    # Neue Spalte statt timestamp zu ueberschreiben: add_cvd resettet am UTC-Tag von
    # timestamp -- in NY-Zeit laege der Reset sonst still woanders.
    # tz_convert (nicht tz_localize!) rechnet denselben Zeitpunkt um und kennt die
    # Sommerzeit-Daten -> nie feste Stunden-Offsets von Hand.
    bars["time_ny"] = bars["timestamp"].dt.tz_convert("America/New_York")
    return bars


# Wie aus fuenf 1m-Werten ein 5m-Wert wird. cvd_high/low bleiben dabei exakt:
# das Extrem der 5 Minuten liegt in einer der 5 Minuten.
FIVE_MIN_AGG = {
    "open": "first",
    "high": "max",
    "low": "min",
    "close": "last",
    "volume": "sum",
    "buy_volume": "sum",
    "sell_volume": "sum",
    "trades": "sum",
    "cvd_open": "first",
    "cvd_high": "max",
    "cvd_low": "min",
    "cvd": "last",
}


def resample_5m(bars: pd.DataFrame) -> pd.DataFrame:
    # Erwartet 1m-Bars mit CVD-Wicks (add_cvd_wicks). Gibt einen EIGENEN 5m-DataFrame
    # zurueck; auf die 1m-Bars kommt er erst ueber attach_5m (dort sitzt der Lookahead-Schutz).
    bucket = bars["timestamp"].dt.floor("5min")
    grouped = bars.groupby(bucket)
    bars_5m = grouped.agg(FIVE_MIN_AGG).reset_index()
    counts = grouped.size().to_numpy()

    # Nur die LETZTE Kerze darf unvollstaendig sein (Daten enden mitten in ihr) ->
    # sie ist noch nicht fertig, also weglassen. Luecken mittendrin: laut abbrechen.
    if (counts[:-1] != 5).any():
        bad = bars_5m.loc[counts != 5, "timestamp"].iloc[0]
        raise ValueError(f"5m-Kerze {bad} hat nicht genau 5 Minuten-Bars")
    if counts[-1] != 5:
        bars_5m = bars_5m.iloc[:-1].copy()

    # Zeitstempel = Kerzen-START. Fertig ist die Kerze erst mit ihrer letzten
    # 1m-Bar (Start + 4 min) -- ab dieser Bar darf die Strategie sie sehen.
    bars_5m["known_at"] = bars_5m["timestamp"] + pd.Timedelta(minutes=4)
    return bars_5m


def attach_5m(bars: pd.DataFrame, bars_5m: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    # Legt 5m-Spalten auf die 1m-Bars: jede 1m-Bar sieht die LETZTE FERTIGE 5m-Kerze.
    # Einzige Stelle, an der 5m-Features auf 1m kommen -> hier sitzt der Lookahead-Schutz.
    # Praefix m5_, weil die 1m-Bars schon open/high/close ... haben.
    # m5_timestamp (Start der sichtbaren Kerze) immer dabei -> nachpruefbar, was sichtbar ist.
    visible = bars_5m[["timestamp", "known_at"] + columns].add_prefix("m5_")
    # merge_asof statt merge + ffill: ffill wuerde auch ECHTE NaN (z.B. "kein Swing")
    # mit alten Werten ueberschreiben. merge_asof nimmt die Werte genau EINER Kerze:
    # der letzten mit known_at <= timestamp ("backward" = nur rueckwaerts schauen).
    bars = pd.merge_asof(bars, visible, left_on="timestamp",
                         right_on="m5_known_at", direction="backward")
    return bars.drop(columns="m5_known_at")
