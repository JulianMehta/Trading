"""Die Backtest-Schleife: laeuft Bar fuer Bar durch die Zeit.

Jede Bar hat ZWEI Phasen, immer in dieser Reihenfolge:
  Phase 1: die offene Order aus der VORHERIGEN Bar fuellen (zum open DIESER Bar)
  Phase 2: die Strategie sieht die fertige Bar und darf ein Signal geben
Dadurch kann ein Signal nie in derselben Bar gefuellt werden, in der es entsteht --
das Lookahead-Verbot steckt in der Form der Schleife, nicht in einer Pruefung,
die man vergessen koennte.

Stand Schritt 5: die Strategie liefert eine Ziel-Position (LONG/FLAT/SHORT), die Engine
macht aus einer Abweichung vom Ist-Zustand eine Order. Order und Fill sind noch stark
vereinfacht -- Schritt 6 bringt orders.py, execution.py (Slippage, Stop/Ziel) und position.py.
"""

import pandas as pd

from strategy.base import FLAT, LONG, SHORT, Strategy


def validate_columns(bars: pd.DataFrame, strategy: Strategy) -> None:
    # Column-Contract: VOR dem Lauf pruefen, statt mitten im Lauf (Bar 40.000) mit einem
    # AttributeError abzustuerzen. Woher die Spalten kommen, ist der Engine egal.
    missing = [col for col in strategy.required_columns if col not in bars.columns]
    if missing:
        raise ValueError(f"{type(strategy).__name__} braucht Spalten, die fehlen: {missing}")


def run_backtest(bars: pd.DataFrame, strategy: Strategy) -> list[dict]:
    validate_columns(bars, strategy)
    fills = []
    position = FLAT
    # Die Ziel-Position "wartet" hier zwischen zwei Schleifendurchlaeufen auf die naechste Bar.
    pending_target = None

    # itertuples statt iterrows: ~13x schneller (gemessen), Zugriff per bar.close.
    # index=False: die Zeilennummer brauchen wir nicht als Feld.
    for bar in bars.itertuples(index=False):
        # Phase 1 -- ZUERST fuellen, was in der vorigen Bar beschlossen wurde.
        if pending_target is not None:
            # Vorlaeufig: Fill genau zum open, ohne Slippage (-> execution.py, Schritt 6).
            fills.append({"timestamp": bar.timestamp, "from": position,
                          "to": pending_target, "price": bar.open})
            position = pending_target
            pending_target = None

        # Phase 2 -- DANACH darf die Strategie die jetzt fertige Bar ansehen.
        target = strategy.generate_signal(bar)
        if target not in (LONG, FLAT, SHORT):
            # z.B. ein vergessenes return (None) -- laut abbrechen statt still nichts tun.
            raise ValueError(f"Ungueltiges Signal {target!r} in Bar {bar.timestamp}")
        # Nur eine ABWEICHUNG vom Ist-Zustand wird zur Order. Die Strategie meldet ihr Ziel
        # in jeder Bar; "weiter LONG" bei offener Long-Position heisst: nichts tun.
        if target != position:
            pending_target = target

    # Ein Signal aus der allerletzten Bar bleibt ungefuellt: es gibt keine
    # naechste Bar, zu deren open es real haette ausgefuehrt werden koennen.
    return fills
