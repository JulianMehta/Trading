"""Die Backtest-Schleife: laeuft Bar fuer Bar durch die Zeit.

Jede Bar hat ZWEI Phasen, immer in dieser Reihenfolge:
  Phase 1: die offene Order aus der VORHERIGEN Bar fuellen (zum open DIESER Bar)
  Phase 2: die Strategie sieht die fertige Bar und darf ein Signal geben
Dadurch kann ein Signal nie in derselben Bar gefuellt werden, in der es entsteht --
das Lookahead-Verbot steckt in der Form der Schleife, nicht in einer Pruefung,
die man vergessen koennte.

Grundgeruest (Schritt 3): Signal, Order und Fill sind noch stark vereinfacht.
Schritt 5 ersetzt signal_fn durch die Strategie, Schritt 6 bringt orders.py,
execution.py (Slippage) und position.py.
"""

from collections.abc import Callable

import pandas as pd


def run_backtest(bars: pd.DataFrame, signal_fn: Callable) -> list[dict]:
    fills = []
    # Die Order "wartet" hier zwischen zwei Schleifendurchlaeufen auf die naechste Bar.
    # Vorlaeufig ist die Order einfach das Signal selbst (z.B. "buy");
    # in Schritt 6 macht orders.py daraus eine richtige Order.
    pending_order = None

    # itertuples statt iterrows: ~13x schneller (gemessen), Zugriff per bar.close.
    # index=False: die Zeilennummer brauchen wir nicht als Feld.
    for bar in bars.itertuples(index=False):
        # Phase 1 -- ZUERST fuellen, was in der vorigen Bar beschlossen wurde.
        if pending_order is not None:
            # Vorlaeufig: Fill genau zum open, ohne Slippage (-> execution.py, Schritt 6).
            fills.append({"timestamp": bar.timestamp, "order": pending_order, "price": bar.open})
            pending_order = None

        # Phase 2 -- DANACH darf die Strategie die jetzt fertige Bar ansehen.
        signal = signal_fn(bar)
        if signal is not None:
            pending_order = signal

    # Ein Signal aus der allerletzten Bar bleibt ungefuellt: es gibt keine
    # naechste Bar, zu deren open es real haette ausgefuehrt werden koennen.
    return fills
