"""Signal -> Order: aus "wo will ich sein" wird "was ist zu tun".

Die Strategie liefert eine Ziel-RICHTUNG (LONG/FLAT/SHORT), die Engine kennt den
Ist-Bestand. Die Differenz ist die Order. Einen Ausfuehrungspreis hat eine Order noch
nicht -- den gibt es erst beim Fill (execution.py): Order = Absicht, Fill = was real geschah.
"""

from dataclasses import dataclass

from config.settings import Settings
from strategy.base import Signal


@dataclass
class Order:
    side: int   # +1 kaufen, -1 verkaufen
    qty: float  # Menge in BTC, immer positiv (die Richtung steckt in side)
    # Wie eine Bracket-Order an der Boerse: Stop + Faktor reisen mit bis zum Fill, denn
    # das Ziel haengt vom ECHTEN Fill-Preis ab, und den gibt es erst in der naechsten Bar.
    stop: float | None = None
    reward_risk: float | None = None


def make_order(signal: Signal, position: float, settings: Settings) -> Order | None:
    # Ziel in BTC minus Ist in BTC = was zu tun ist. Beispiele mit qty = 1:
    #   FLAT -> LONG:   1 - 0 = +1  -> 1 BTC kaufen
    #   LONG -> FLAT:   0 - 1 = -1  -> 1 BTC verkaufen
    #   LONG -> SHORT: -1 - 1 = -2  -> 2 BTC verkaufen (schliessen UND umdrehen). ACHTUNG:
    #   Position.apply_fill lehnt das ab (ValueError) -- Strategien muessen erst FLAT gehen.
    # Ist in BTC (nicht als Richtung), weil ab Schritt 6d auch ein Stop-Fill den Bestand
    # aendert -- und ein Fill kennt Mengen, keine Richtungen.
    change = signal.target * settings.qty - position
    if change == 0:
        return None  # schon am Ziel: "weiter LONG" bei offenem Long heisst nichts tun
    side = 1 if change > 0 else -1
    return Order(side=side, qty=abs(change), stop=signal.stop, reward_risk=signal.reward_risk)
