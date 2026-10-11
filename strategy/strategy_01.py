"""strategy_01 -- Absorption (Trendfortsetzung).

Verbindliche Regeln: strategy/strategy_01_spec.md. Hier steckt NUR die Zustandsmaschine.
Alles, was sich aus den Bars allein berechnen laesst (NY-Zeit, Swings, 5m-Trend), kommt
fertig als Spalte aus data/processor.py (siehe required_columns).

Drei Zustaende, beschrieben fuer den Uptrend (Downtrend gespiegelt):
  OBSERVE   beobachtet das letzte unverbrauchte 5m-Swing-Low der Session
  WAIT      Absorption erkannt (CVD unter dem CVD-Level, Preis NICHT unter dem Level)
            -> wartet auf einen FRISCHEN 1m-Schluss ueber dem festgehaltenen 1m-Swing-High
               (vorige Bar schloss noch darunter)
  IN_TRADE  Position offen. Stop (1 Tick jenseits des Extrems der 5m-Kerze der Absorption)
            und Ziel (reward_risk x Stop-Abstand) fuehrt die ENGINE aus. Sieht die Strategie
            danach position.qty == 0, ist der Trade vorbei -> OBSERVE (mehrere Trades pro
            Tag moeglich). Sonst 16:29-Zwangsschluss.
"""

from dataclasses import dataclass

import pandas as pd

from strategy.base import FLAT, LONG, SHORT, Signal, Strategy

OBSERVE = "observe"
WAIT = "wait"
IN_TRADE = "in_trade"

# NY-Uhrzeiten als "Minuten seit Mitternacht": ein Zahlenvergleich statt Stunde und
# Minute getrennt. Bar-Zeitstempel = Bar-START.
SESSION_START = 9 * 60 + 30  # die 9:30-Bar beginnt einen neuen Session-Tag
# Zwangsschluss: in der 16:29-Bar FLAT -> Fill zum open der 16:30-Bar. Weil diese Bar
# vorher aussteigt, ist 16:28 automatisch die letzte Bar mit Entry-Signal.
CLOSE_BAR = 16 * 60 + 29


@dataclass
class Level:
    # Ein beobachtbares 5m-Swing-Level. used = verbraucht: der Preis war schon jenseits,
    # oder es hat schon ein Setup ausgeloest (ein Level -> hoechstens EIN Setup).
    price: float
    cvd: float
    start: pd.Timestamp  # erste Kerze des Swing-Musters (zum Nachpruefen im Log)
    used: bool = False


# Die drei Vergleiche der Strategie, je fuer beide Richtungen. Steht die Spiegelung
# nur HIER, kann sie nicht an einer von fuenf Stellen vergessen werden.
def breaks_price(bar, level_price: float, direction: int) -> bool:
    # Long beobachtet ein Swing-LOW: verletzt, wenn der Wick darunter geht.
    return bar.low < level_price if direction == LONG else bar.high > level_price


def breaks_cvd(bar, level_cvd: float, direction: int) -> bool:
    return bar.cvd_low < level_cvd if direction == LONG else bar.cvd_high > level_cvd


def breaks_out(bar, ref: float, direction: int) -> bool:
    # FRISCHER 1m-BOS in Trendrichtung: jetzt Schluss jenseits der Referenz, vorher noch
    # diesseits. Nur "liegt jenseits" wuerde auch feuern, wenn der Ausbruch schon VOR der
    # Absorption passiert war -- dann fiele die Bestaetigung still weg (Spec, Annahme 4).
    # prev_close NaN (allererste Bar): Vergleich ist False -> kein Entry.
    if direction == LONG:
        return bar.close > ref and bar.prev_close <= ref
    return bar.close < ref and bar.prev_close >= ref


class Strategy01(Strategy):
    required_columns = [
        "timestamp", "time_ny", "high", "low", "close", "prev_close", "cvd_high", "cvd_low",
        "low_5m_so_far", "high_5m_so_far",  # Stop: Extrem der 5m-Kerze der Absorption
        "swing_high", "swing_low",  # 1m-Swings: Entry-Referenz
        "m5_timestamp", "m5_trend",  # zuletzt FERTIGE 5m-Kerze (attach_5m)
        "m5_swing_high", "m5_swing_high_cvd",
        "m5_swing_low", "m5_swing_low_cvd", "m5_swing_start",
    ]

    def __init__(self, tick_size: float, reward_risk: float = 1.3, trade_weekends: bool = False):
        # tick_size OHNE Default: kommt aus den Settings (main.py) -- so kann der Stop-Abstand
        # nie still von dem Instrument abweichen, das die Engine handelt.
        self.tick_size = tick_size
        # Ziel = reward_risk x Stop-Abstand; ausrechnen tut es die Engine vom echten Fill aus.
        self.reward_risk = reward_risk
        # Sa/So hat die NY-Session keine Bedeutung (kein US-Markt, ~1/3 des Volumens).
        # Als Parameter, damit man es bewusst einschalten kann -- nicht per Code-Aenderung.
        self.trade_weekends = trade_weekends
        self.state = OBSERVE
        self.session_start = None  # UTC-Zeit der heutigen 9:30-Bar; None = keine Session
        # Nach Richtung sortiert: levels[LONG] = letztes Session-5m-Swing-LOW (wird im
        # Uptrend beobachtet), levels[SHORT] = letztes Swing-HIGH. So ist der Code fuer
        # beide Richtungen derselbe: beobachtet wird levels[trend].
        self.levels = {LONG: None, SHORT: None}
        # Entry-Referenz je Richtung: Long wartet auf Schluss ueber dem letzten 1m-Swing-HIGH.
        self.last_1m_swing = {LONG: float("nan"), SHORT: float("nan")}
        # attach_5m wiederholt dieselbe 5m-Kerze in 5 Zeilen -> merken, welche schon dran war.
        self.last_m5 = None
        # Das laufende Setup (nur in WAIT / IN_TRADE gueltig)
        self.direction = None
        self.setup_level = None
        self.entry_ref = None
        self.absorption_bucket = None  # Start der 5m-Kerze, in der die Absorption lag
        self.stop_extreme = None  # deren Tief (Long) / Hoch (Short), so weit bisher bekannt
        self.stop = None  # Stop-Preis des laufenden Trades
        # Jede Zustandsaenderung mit Grund -> nachvollziehbar, WARUM gehandelt wurde.
        self.events = []

    def generate_signal(self, bar, position) -> Signal:
        # ZUERST: hat die Engine den Trade per Stop/Ziel geschlossen? Steht vor dem
        # Session-Ende, sonst wuerde ein Stop in der 16:29-Bar als Zwangsschluss geloggt.
        # (In der Bar des Entry-Signals ist qty noch 0 -- da ist der Zustand aber erst
        # NACH dieser Pruefung auf IN_TRADE gesprungen; gefuellt wird zum naechsten open.)
        if self.state == IN_TRADE and position.qty == 0:
            self._log(bar, "ausstieg (Stop/Ziel)")
            self.state = OBSERVE

        minute = bar.time_ny.hour * 60 + bar.time_ny.minute
        # Am Wochenende startet einfach keine Session: session_start bleibt None, also
        # wird unten nicht gehandelt. Die Buchfuehrung laeuft trotzdem weiter.
        # dayofweek: Mo=0 ... Sa=5, So=6 -- in NY-Zeit, damit "Samstag" der NY-Samstag ist.
        weekend = bar.time_ny.dayofweek >= 5
        if minute == SESSION_START and (self.trade_weekends or not weekend):
            self._start_session(bar)

        # Diese zwei laufen in JEDER Bar, egal in welchem Zustand: auch waehrend eines
        # Setups oder Trades muss klar sein, welches das letzte Swing ist und ob ein
        # Level schon verbraucht wurde -- sonst stimmt danach die Beobachtung nicht.
        self._remember_1m_swing(bar)
        self._update_levels(bar)

        if minute >= CLOSE_BAR or minute < SESSION_START:
            if self.session_start is not None:
                self._end_session(bar)
            return Signal(FLAT)
        if self.session_start is None:  # Wochenende oder Tag ohne 9:30-Bar: nicht handeln
            return Signal(FLAT)

        if self.state == OBSERVE:
            self._look_for_absorption(bar)
        elif self.state == WAIT:
            self._check_setup(bar)
        # Ziel-Position: im Trade die Trade-Richtung (Stop + Faktor liest die Engine nur
        # beim Einstieg, danach ignoriert sie sie), sonst FLAT.
        if self.state == IN_TRADE:
            return Signal(self.direction, self.stop, self.reward_risk)
        return Signal(FLAT)

    # --- Session ------------------------------------------------------------

    def _start_session(self, bar):
        # Intraday: Levels vom Vortag gelten nie. Der Trend kommt dagegen durchgehend
        # aus dem processor und wird hier nicht zurueckgesetzt.
        self.session_start = bar.timestamp
        self.levels = {LONG: None, SHORT: None}
        self.state = OBSERVE

    def _end_session(self, bar):
        if self.state == WAIT:
            self._log(bar, "verfallen (Session-Ende)")
        elif self.state == IN_TRADE:
            self._log(bar, "zwangsschluss")
        self.session_start = None
        self.levels = {LONG: None, SHORT: None}
        self.state = OBSERVE

    # --- laeuft in jeder Bar ------------------------------------------------

    def _remember_1m_swing(self, bar):
        if pd.notna(bar.swing_high):
            self.last_1m_swing[LONG] = bar.swing_high
        if pd.notna(bar.swing_low):
            self.last_1m_swing[SHORT] = bar.swing_low

    def _update_levels(self, bar):
        # 1) Verbrauch: war der Preis per Wick jenseits eines Levels, ist es keine
        #    intakte Verteidigungslinie mehr -- gilt unabhaengig vom Trend.
        for direction, level in self.levels.items():
            if level is not None and breaks_price(bar, level.price, direction):
                level.used = True

        # 2) Neue 5m-Kerze sichtbar? Nur beim ersten Auftauchen auswerten.
        if bar.m5_timestamp == self.last_m5:
            return
        self.last_m5 = bar.m5_timestamp
        # Nur Swings, deren ERSTE Kerze in der heutigen Session liegt (ab 9:30).
        if (self.session_start is None or pd.isna(bar.m5_swing_start)
                or bar.m5_swing_start < self.session_start):
            return
        # Ein neuer Swing ersetzt den alten: beobachtet wird immer der AKTUELLSTE.
        # (Er kann in dieser Bar nicht schon verletzt sein: sein Level enthaelt sie.)
        if pd.notna(bar.m5_swing_low):
            self.levels[LONG] = Level(bar.m5_swing_low, bar.m5_swing_low_cvd, bar.m5_swing_start)
        if pd.notna(bar.m5_swing_high):
            self.levels[SHORT] = Level(bar.m5_swing_high, bar.m5_swing_high_cvd, bar.m5_swing_start)

    # --- die Zustaende ------------------------------------------------------

    def _look_for_absorption(self, bar):
        if pd.isna(bar.m5_trend):  # vor dem ersten BOS: Trend unbekannt -> keine Trades
            return
        trend = int(bar.m5_trend)
        level = self.levels[trend]
        if level is None or level.used:
            return
        # Hat der Preis das Level in DIESER Minute verletzt, hat _update_levels es schon
        # als verbraucht markiert -> Preis UND CVD zugleich ergibt KEINE Absorption.
        if breaks_cvd(bar, level.cvd, trend):
            level.used = True  # dieses Level loest nie wieder ein Setup aus
            self.state = WAIT
            self.direction = trend
            self.setup_level = level
            # Festhalten, NICHT verschieben: ein spaeteres 1m-Swing aendert die Referenz nicht.
            self.entry_ref = self.last_1m_swing[trend]
            # Kerze der Absorption merken: ihr Extrem wird der Stop (bis zum Entry waechst es mit).
            self.absorption_bucket = bar.timestamp.floor("5min")
            self.stop_extreme = bar.low_5m_so_far if trend == LONG else bar.high_5m_so_far
            self.stop = None
            self._log(bar, "absorption")

    def _check_setup(self, bar):
        # Laeuft die 5m-Kerze der Absorption noch, waechst ihr Extrem mit -- der Stop ist
        # "so wie beim Entry bekannt" (Spec). Ist sie vorbei, steht es fest.
        if bar.timestamp.floor("5min") == self.absorption_bucket:
            self.stop_extreme = bar.low_5m_so_far if self.direction == LONG else bar.high_5m_so_far

        # Reihenfolge = Vorrang: Invalidierungen vor dem Entry (konservativ).
        if bar.m5_trend != self.direction:
            self._cancel(bar, "verworfen: 5m-BOS gegen den Trend")
        elif breaks_price(bar, self.setup_level.price, self.direction):
            self._cancel(bar, "verworfen: Preis durch das Level")
        elif breaks_out(bar, self.entry_ref, self.direction):
            # 1 Tick jenseits des Extrems: Long darunter, Short darueber.
            stop = self.stop_extreme - self.direction * self.tick_size
            if (bar.close - stop) * self.direction <= 0:
                # Der Preis ist schon jenseits des Stops (z.B. Short ueber dem Hoch der
                # Kerze) -- ein Stop auf der Gewinnseite ist unmoeglich -> kein Trade.
                self._cancel(bar, "verworfen: Stop jenseits des Einstiegs")
            else:
                self.stop = stop
                self.state = IN_TRADE
                self._log(bar, "entry")

    def _cancel(self, bar, reason):
        # Danach normal weiter mit dem naechsten Swing (das Setup-Level ist verbraucht).
        self.state = OBSERVE
        self._log(bar, reason)

    def _log(self, bar, event):
        self.events.append({
            "timestamp": bar.timestamp,
            "event": event,
            "direction": self.direction,
            "level": self.setup_level.price,
            "level_cvd": self.setup_level.cvd,
            "level_start": self.setup_level.start,
            "entry_ref": self.entry_ref,
            "stop": self.stop,
        })
