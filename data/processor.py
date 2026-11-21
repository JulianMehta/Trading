"""Features zur LAUFZEIT aus den Bars berechnen (nie in Dateien cachen).

Regeln fuer jede Funktion hier:
1. Gibt eine KOPIE zurueck -- die uebergebenen Bars bleiben unveraendert.
2. KEIN Lookahead: der Wert in Bar i darf nur Bars bis einschliesslich i benutzen.
   Verboten sind z.B. .max()/.mean() ueber die ganze Spalte oder .shift(-1).
"""

import numpy as np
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


def add_prev_close(bars: pd.DataFrame) -> pd.DataFrame:
    bars = bars.copy()
    # Schluss der VORIGEN Bar -> "war der Preis vorher noch diesseits?" (frischer Durchbruch).
    # shift(1) schiebt die Werte eine Zeile nach UNTEN = Blick zurueck (erlaubt).
    # shift(-1) wuerde die naechste Bar holen (Lookahead). Erste Bar: NaN (keine Vorgaengerin).
    bars["prev_close"] = bars["close"].shift(1)
    return bars


def add_5m_so_far(bars: pd.DataFrame) -> pd.DataFrame:
    bars = bars.copy()
    # Tief/Hoch der LAUFENDEN 5m-Kerze, nur bis EINSCHLIESSLICH dieser 1m-Bar. Anders als
    # attach_5m (nur fertige Kerzen) ist das die halbe Kerze "so weit bekannt" -- fuer den
    # Stop der CVD-Strategie, falls der Entry noch in der Kerze der Absorption liegt.
    # cummin/cummax laufen nur vorwaerts durch die Gruppe -> kein Blick in die Zukunft.
    bucket = bars["timestamp"].dt.floor("5min")
    bars["low_5m_so_far"] = bars.groupby(bucket)["low"].cummin()
    bars["high_5m_so_far"] = bars.groupby(bucket)["high"].cummax()
    return bars


def add_ny_time(bars: pd.DataFrame) -> pd.DataFrame:
    bars = bars.copy()
    # Neue Spalte statt timestamp zu ueberschreiben: add_cvd resettet am UTC-Tag von
    # timestamp -- in NY-Zeit laege der Reset sonst still woanders.
    # tz_convert (nicht tz_localize!) rechnet denselben Zeitpunkt um und kennt die
    # Sommerzeit-Daten -> nie feste Stunden-Offsets von Hand.
    bars["time_ny"] = bars["timestamp"].dt.tz_convert("America/New_York")
    return bars


def add_day_open(bars: pd.DataFrame) -> pd.DataFrame:
    # Erwartet time_ny (add_ny_time). Eroeffnung des NY-Handelstags = open seiner ERSTEN Bar.
    # transform("first") schreibt diesen einen Wert in jede Bar des Tages zurueck. Die erste
    # Bar liegt fuer jede Bar desselben Tages in der Vergangenheit -> kein Lookahead.
    bars = bars.copy()
    day = bars["time_ny"].dt.date
    bars["day_open"] = bars.groupby(day)["open"].transform("first")
    return bars


def add_bars_left(bars: pd.DataFrame) -> pd.DataFrame:
    # Erwartet time_ny. Wie viele Bars kommen HEUTE (NY-Handelstag) noch? 0 = letzte Bar.
    # AUSNAHME von Regel 2: zaehlt Bars, die erst noch kommen. Erlaubt, weil die Zahl nur vom
    # Boersenkalender abhaengt (Handelszeiten, auch halbe Tage, stehen vorher fest) -- sie
    # verraet keinen einzigen Preis. Eine feste Uhrzeit (14:30) ginge an halben Tagen schief.
    # Voraussetzung: nur GANZE Tage in den Daten (ein Download mitten in der Sitzung haette
    # einen zu kurzen letzten Tag).
    bars = bars.copy()
    day = bars["time_ny"].dt.date
    # cumcount nummeriert die Bars jeder Gruppe durch; ascending=False zaehlt von hinten.
    bars["bars_left"] = bars.groupby(day).cumcount(ascending=False)
    return bars


def add_day_log_return(bars: pd.DataFrame) -> pd.DataFrame:
    # Erwartet day_open (add_day_open). Koerper der Tageskerze BIS zu dieser Bar als
    # Log-Return; in der letzten Bar des Tages = der ganze Tageskoerper.
    # Log statt Prozent: gleich grosse Bewegungen nach oben und unten sind gleich gross
    # (+10 % und -9,1 % sind beide ln-Betrag 0,095) und Log-Returns lassen sich addieren.
    bars = bars.copy()
    bars["day_log_return"] = np.log(bars["close"] / bars["day_open"])
    return bars


def add_day_vol(bars: pd.DataFrame, window: int = 20) -> pd.DataFrame:
    # Erwartet time_ny und day_log_return. Schwankung (Std) der Tageskoerper der letzten
    # `window` FERTIGEN Tage, OHNE heute -> Massstab dafuer, ob der heutige Koerper extrem ist.
    bars = bars.copy()
    day = bars["time_ny"].dt.date
    # Eine Zeile je Tag: der Wert der letzten Bar = ganzer Tageskoerper.
    daily = bars.groupby(day)["day_log_return"].last()
    # shift(1): Tag d sieht nur die Tage d-window .. d-1. Ohne steckte der heutige Koerper
    # schon in der Std, mit der er verglichen wird -- ein grosser Tag hoebe seine eigene Schwelle.
    # Die ersten `window` Tage: NaN (rolling braucht ein volles Fenster).
    vol = daily.rolling(window).std().shift(1)
    bars["day_vol"] = day.map(vol)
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


def add_swings(bars: pd.DataFrame) -> pd.DataFrame:
    # Fuer 1m-Bars UND den 5m-DataFrame (braucht nur OHLC + cvd_high/low + timestamp).
    # Swing-High = Up, (Dojis), Down; Swing-Low = Down, (Dojis), Up. Eingetragen in der
    # Zeile der LETZTEN Kerze des Musters -- erst mit ihrem Schluss ist er bekannt.
    # Alle anderen Zeilen: NaN = "kein Swing".
    bars = bars.copy()
    direction = np.sign(bars["close"] - bars["open"])  # +1 Up, -1 Down, 0 Doji

    # Jede Nicht-Doji-Kerze beginnt eine Gruppe, Dojis haengen an der Gruppe davor.
    group = (direction != 0).cumsum()
    grouped = bars.groupby(group)
    per_group = pd.DataFrame({
        "direction": direction.groupby(group).first(),  # Richtung der Kerze, die die Gruppe beginnt
        "high": grouped["high"].max(),
        "low": grouped["low"].min(),
        "cvd_high": grouped["cvd_high"].max(),
        "cvd_low": grouped["cvd_low"].min(),
        "start": grouped["timestamp"].first(),  # erste Kerze der Gruppe
    })

    # Jede Zeile bekommt die Werte der VORIGEN Gruppe. Die ist abgeschlossen, denn sie
    # endet genau dort, wo die aktuelle Kerze beginnt. NICHT die eigene Gruppe nehmen:
    # deren spaetere Dojis liegen noch in der Zukunft (Lookahead).
    prev = per_group.reindex(group - 1)
    prev.index = bars.index

    is_high = (prev["direction"] == 1) & (direction == -1)
    is_low = (prev["direction"] == -1) & (direction == 1)
    # Muster ueber den CVD-Reset hinweg: Preis-Level gilt, CVD-Level nicht vergleichbar.
    same_cvd_day = prev["start"].dt.floor("D") == bars["timestamp"].dt.floor("D")

    bars["swing_high"] = np.maximum(prev["high"], bars["high"]).where(is_high)
    bars["swing_low"] = np.minimum(prev["low"], bars["low"]).where(is_low)
    bars["swing_high_cvd"] = np.maximum(prev["cvd_high"], bars["cvd_high"]).where(is_high & same_cvd_day)
    bars["swing_low_cvd"] = np.minimum(prev["cvd_low"], bars["cvd_low"]).where(is_low & same_cvd_day)
    # Beginn des Musters (erste Kerze der vorigen Gruppe): damit man pruefen kann, ob
    # ein Swing KOMPLETT in einem Zeitfenster liegt (CVD-Strategie: nur Session-Swings).
    bars["swing_start"] = prev["start"].where(is_high | is_low)
    return bars


def add_trend(bars: pd.DataFrame) -> pd.DataFrame:
    # Fuer den 5m-DataFrame nach add_swings. Break of Structure (BOS): Kerze SCHLIESST
    # ueber dem letzten Swing-High (+1) bzw. unter dem letzten Swing-Low (-1).
    # trend = Richtung des letzten BOS; NaN bis zum ersten BOS im Datensatz.
    bars = bars.copy()
    # ffill hier ABSICHTLICH: "letztes bekanntes Level" = Level weitertragen.
    # shift(1): nur Swings aus FRUEHEREN Kerzen -- gebrochen wird das Level, das galt,
    # waehrend die Kerze entstand. Einen selbst bestaetigten Swing kann sie nie brechen.
    last_high = bars["swing_high"].ffill().shift(1)
    last_low = bars["swing_low"].ffill().shift(1)
    breaks_up = bars["close"] > last_high
    breaks_down = bars["close"] < last_low
    if (breaks_up & breaks_down).any():
        bad = bars.loc[breaks_up & breaks_down, "timestamp"].iloc[0]
        raise ValueError(f"5m-Kerze {bad} bricht Swing-High UND Swing-Low gleichzeitig")

    bars["bos"] = np.select([breaks_up, breaks_down], [1, -1], default=np.nan)
    bars["trend"] = bars["bos"].ffill()
    return bars
