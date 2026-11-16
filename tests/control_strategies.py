"""Zwei Kontroll-Strategien, die nie gehandelt werden -- sie pruefen die MASCHINE.

RandomStrategy: hat sicher KEINE Kante. Kommt trotzdem Gewinn heraus, schenkt die Engine Geld.
CheatStrategy:  hat sicher einen Lookahead. Sieht sie nicht traumhaft aus oder meldet der
                Praefix-Test ihre Spalte nicht, koennen unsere Tests Lookahead gar nicht finden.
Bewusst in tests/ und nicht in strategy/: niemand soll sie versehentlich ernst nehmen.
"""

import numpy as np
import pandas as pd

from strategy.base import FLAT, LONG, SHORT, Signal, Strategy


class RandomStrategy(Strategy):
    required_columns = ["timestamp"]

    def __init__(self, seed: int, p_trade: float, hold_bars: int = 5):
        # Eigener Zufallsgenerator je Objekt: gleicher Seed -> exakt dieselben Trades.
        self.rng = np.random.default_rng(seed)
        self.p_trade = p_trade      # Wahrscheinlichkeit je Bar (wenn flat), einzusteigen
        self.hold_bars = hold_bars  # fester Ausstieg: so viele Bars nach dem Einstiegs-Signal
        self.target = FLAT
        self.bars_to_go = 0

    def generate_signal(self, bar, position) -> Signal:
        if self.target != FLAT:
            self.bars_to_go -= 1
            if self.bars_to_go <= 0:
                self.target = FLAT
        # position.qty == 0: erst wieder einsteigen, wenn der Ausstieg wirklich gefuellt ist.
        elif position.qty == 0 and self.rng.random() < self.p_trade:
            # Richtung per Muenzwurf: so hebt sich ein Aufwaertstrend der Daten im Schnitt auf.
            self.target = LONG if self.rng.random() < 0.5 else SHORT
            self.bars_to_go = self.hold_bars
        return Signal(self.target)


def add_next_close(bars: pd.DataFrame) -> pd.DataFrame:
    # ABSICHTLICH VERBOTEN: shift(-1) holt den Schluss der NAECHSTEN Bar in die aktuelle Zeile.
    bars = bars.copy()
    bars["next_close"] = bars["close"].shift(-1)
    return bars


class CheatStrategy(Strategy):
    required_columns = ["close", "next_close"]

    def generate_signal(self, bar, position) -> Signal:
        if pd.isna(bar.next_close):  # letzte Bar: keine Zukunft mehr da
            return Signal(FLAT)
        if bar.next_close > bar.close:
            want = LONG
        elif bar.next_close < bar.close:
            want = SHORT
        else:
            want = FLAT
        # Die Position kann nicht direkt umdrehen (ValueError) -> erst flat, dann neu.
        held = 0 if position.qty == 0 else (LONG if position.qty > 0 else SHORT)
        if held != FLAT and want != held:
            return Signal(FLAT)
        return Signal(want)
