"""Der Vertrag, den JEDE Strategie erfuellen muss.

Eine Strategie ...
1. deklariert in `required_columns`, welche Spalten sie aus den Bars liest
   (die Engine prueft das VOR dem Lauf -- Column-Contract), und
2. beantwortet in `generate_signal(bar)` nach jeder fertigen Bar die Frage:
   "Wo will ich jetzt sein?" -> LONG, FLAT oder SHORT (Ziel-Position).

Die Strategie bekommt nur die EINE aktuelle Bar, nie den ganzen DataFrame --
so kann sie gar nicht in die Zukunft schauen. Braucht sie Vergangenheit,
kommt die als Feature-Spalte aus data/processor.py.
"""

from abc import ABC, abstractmethod

# Ziel-Positionen als Namen statt nackter Zahlen: `return LONG` liest sich
# eindeutiger als `return 1`, und ein Tippfehler im Namen faellt sofort auf.
LONG = 1
FLAT = 0
SHORT = -1


class Strategy(ABC):
    # Klassen-Attribut: jede konkrete Strategie ueberschreibt es mit ihrer Liste,
    # z.B. required_columns = ["close", "cvd"].
    required_columns: list[str] = []

    @abstractmethod
    def generate_signal(self, bar) -> int:
        # Wird nach JEDER fertigen Bar aufgerufen. Gibt LONG, FLAT oder SHORT zurueck.
        # Die Engine macht daraus die noetige Order und fuellt sie zum open der
        # NAECHSTEN Bar. Die Strategie muss ihre aktuelle Position also nicht kennen.
        ...
