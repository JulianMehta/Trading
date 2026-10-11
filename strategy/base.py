"""Der Vertrag, den JEDE Strategie erfuellen muss.

Eine Strategie ...
1. deklariert in `required_columns`, welche Spalten sie aus den Bars liest
   (die Engine prueft das VOR dem Lauf -- Column-Contract), und
2. beantwortet in `generate_signal(bar, position)` nach jeder fertigen Bar die Frage:
   "Wo will ich jetzt sein?" -> ein Signal: LONG, FLAT oder SHORT (Ziel-Position),
   bei einem Einstieg dazu Stop + Chance/Risiko-Faktor.

Die Strategie bekommt nur die EINE aktuelle Bar, nie den ganzen DataFrame --
so kann sie gar nicht in die Zukunft schauen. Braucht sie Vergangenheit,
kommt die als Feature-Spalte aus data/processor.py.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

# Ziel-Positionen als Namen statt nackter Zahlen: `return LONG` liest sich
# eindeutiger als `return 1`, und ein Tippfehler im Namen faellt sofort auf.
LONG = 1
FLAT = 0
SHORT = -1


@dataclass
class Signal:
    target: int  # LONG, FLAT oder SHORT: wo will ich nach dieser Bar sein?
    # Nur fuer einen NEUEN Einstieg gelesen, sonst ignoriert. Stop und Faktor kommen
    # zusammen oder gar nicht. Das Ziel rechnet die Engine erst nach dem Fill, vom ECHTEN
    # Fill-Preis: Ziel = Fill +/- reward_risk x |Fill - Stop| -- so stimmt das Verhaeltnis
    # Chance/Risiko auch nach Slippage.
    stop: float | None = None
    reward_risk: float | None = None


class Strategy(ABC):
    # Klassen-Attribut: jede konkrete Strategie ueberschreibt es mit ihrer Liste,
    # z.B. required_columns = ["close", "cvd"].
    required_columns: list[str] = []

    @abstractmethod
    def generate_signal(self, bar, position) -> Signal:
        # Wird nach JEDER fertigen Bar aufgerufen. Die Engine macht aus dem Signal die
        # noetige Order und fuellt sie zum open der NAECHSTEN Bar.
        # position (engine.position.Position) NUR LESEN: daran sieht die Strategie, ob die
        # Engine sie per Stop/Ziel aus dem Trade genommen hat (position.qty == 0).
        # (Kein Typ-Hinweis: base.py soll nichts aus engine/ importieren.)
        ...
