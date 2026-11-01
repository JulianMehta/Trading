"""mean_reg_extreme -- wie mean_reg_control, aber nur nach EXTREMEN Tageskerzen.

Regel:
1. War der Koerper der Vortageskerze extrem? |ln(Schluss/Eroeffnung)| >= k x Std der
   Tageskoerper der 20 Tage DAVOR (day_vol, nur Vergangenheit). Nein -> kein Trade.
2. Ja -> wie die Kontrolle: gruen -> SHORT, rot -> LONG, Einstieg zum open, Ausstieg
   30 min vor Schluss.

Erbt alles von MeanRegControl und tauscht NUR die Entscheidung next_target aus -> der
Vergleich mit der Kontrolle ist fair: der einzige Unterschied ist der Filter.
In den ersten 20 Tagen gibt es noch keine day_vol (NaN) -> dort kein Trade.
"""

from strategy.base import FLAT
from strategy.mean_reg_control import MeanRegControl


class MeanRegExtreme(MeanRegControl):
    required_columns = MeanRegControl.required_columns + ["day_log_return", "day_vol"]

    def __init__(self, k: float = 1.5):
        super().__init__()  # setzt self.target wie bei der Kontrolle
        self.k = k  # Schwelle in Vielfachen der ueblichen Schwankung

    def next_target(self, bar) -> int:
        # 1. Koerper gross genug? "not ... >=" statt "<": ist day_vol NaN (Anlaufzeit), ist
        # JEDER Vergleich False -> "not False" -> FLAT. Mit "<" waere es auch False -> Trade!
        if not abs(bar.day_log_return) >= self.k * bar.day_vol:
            return FLAT
        # 2. Richtung: genau die Entscheidung der Kontrolle.
        return super().next_target(bar)
