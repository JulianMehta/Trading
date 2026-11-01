"""mean_reg_control -- Kontroll-Strategie: Mean Reversion von einem Tag auf den naechsten.

Regel:
- Schloss gestern ueber seiner Eroeffnung (gruene Tageskerze) -> heute zum open SHORT,
  darunter (rote Kerze) -> LONG, genau gleich -> heute kein Trade.
- Ausstieg 30 min vor Schluss desselben Tages. Nie ueber Nacht, kein Stop, kein Ziel.

Gebaut fuer 1h-Bars von Yahoo (9:30, 10:30 ... 15:30 NY): die letzte Bar beginnt 30 min
vor Schluss. Die Engine fuellt ein Signal aus Bar i zum open von Bar i+1, also:
  vorletzte Bar (bars_left == 1): FLAT -> Ausstieg zum open der letzten Bar (15:30)
  letzte Bar    (bars_left == 0): Tageskerze fertig -> Richtung fuer MORGEN, gefuellt zum
                                   open der ersten Bar des naechsten Handelstags (9:30)
An halben Tagen (13:00 Schluss) fehlt bei Yahoo die letzte halbe Stunde -> dort ist die
letzte Bar 11:30, der Ausstieg also 90 statt 30 min vor Schluss.
"""

from strategy.base import FLAT, LONG, SHORT, Signal, Strategy


class MeanRegControl(Strategy):
    required_columns = ["timestamp", "close", "day_open", "bars_left"]

    def __init__(self):
        # Ziel fuer den laufenden Tag. FLAT, bis die erste Tageskerze fertig ist -> am
        # ersten Tag der Daten gibt es noch keinen Trade.
        self.target = FLAT

    def generate_signal(self, bar, position) -> Signal:
        if bar.bars_left == 1:
            self.target = FLAT
        elif bar.bars_left == 0:
            # Der Ausstieg aus der vorletzten Bar wurde zum open DIESER Bar gefuellt. Ist
            # trotzdem noch etwas offen (Tag mit nur einer Bar), wuerde der Trade still
            # ueber Nacht laufen -> laut abbrechen.
            if position.qty != 0:
                raise ValueError(f"Position am Tagesende noch offen ({bar.timestamp})")
            self.target = self.next_target(bar)
        # Alle anderen Bars: Ziel halten -- die Engine macht daraus keine Order.
        return Signal(self.target)

    def next_target(self, bar) -> int:
        # Wo will ich MORGEN sein? Nur in der letzten Bar des Tages gefragt. Eigene Methode,
        # damit Varianten (mean_reg_extreme) NUR diese Entscheidung austauschen und alles
        # andere (Ausstieg, Sicherheitsnetz) garantiert gleich bleibt.
        # close der letzten Bar = Tagesschluss.
        if bar.close > bar.day_open:
            return SHORT
        if bar.close < bar.day_open:
            return LONG
        return FLAT
