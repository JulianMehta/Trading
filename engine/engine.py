"""Die Backtest-Schleife: laeuft Bar fuer Bar durch die Zeit.

Jede Bar hat ZWEI Phasen, immer in dieser Reihenfolge:
  Phase 1: die offene Order aus der VORHERIGEN Bar fuellen (zum open DIESER Bar)
  Phase 2: die Strategie sieht die fertige Bar und darf ein Signal geben
Dadurch kann ein Signal nie in derselben Bar gefuellt werden, in der es entsteht --
das Lookahead-Verbot steckt in der Form der Schleife, nicht in einer Pruefung,
die man vergessen koennte.

Fluss: Strategie -> Ziel-Richtung -> orders.make_order (Order) -> execution.fill_at_open
(Fill, mit Slippage + Gebuehr) -> Ist-Bestand nachfuehren.
Stand Schritt 6b: der Bestand ist noch eine nackte Zahl (BTC). Schritt 6c macht daraus
die Klasse Position (Einstiegspreis, P&L, Konto), 6d bringt Stop/Ziel innerhalb der Bar.
"""

import pandas as pd

from config.settings import Settings
from engine.execution import Fill, fill_at_open
from engine.orders import make_order
from strategy.base import FLAT, LONG, SHORT, Strategy


def validate_columns(bars: pd.DataFrame, strategy: Strategy) -> None:
    # Column-Contract: VOR dem Lauf pruefen, statt mitten im Lauf (Bar 40.000) mit einem
    # AttributeError abzustuerzen. Woher die Spalten kommen, ist der Engine egal.
    missing = [col for col in strategy.required_columns if col not in bars.columns]
    if missing:
        raise ValueError(f"{type(strategy).__name__} braucht Spalten, die fehlen: {missing}")


def run_backtest(bars: pd.DataFrame, strategy: Strategy, settings: Settings) -> list[Fill]:
    validate_columns(bars, strategy)
    fills = []
    # Ist-Bestand in BTC: +1.0 = 1 BTC long, -1.0 = 1 BTC short, 0.0 = flat.
    position = 0.0
    # Die Order "wartet" hier zwischen zwei Schleifendurchlaeufen auf die naechste Bar.
    pending_order = None

    # itertuples statt iterrows: ~13x schneller (gemessen), Zugriff per bar.close.
    # index=False: die Zeilennummer brauchen wir nicht als Feld.
    for bar in bars.itertuples(index=False):
        # Phase 1 -- ZUERST fuellen, was in der vorigen Bar beschlossen wurde.
        if pending_order is not None:
            fill = fill_at_open(pending_order, bar, settings)
            fills.append(fill)
            # Bestand aus dem FILL nachfuehren, nicht aus dem Signal: zaehlen soll, was
            # real geschah (ab 6d kann auch ein Stop den Bestand aendern).
            position += fill.side * fill.qty
            pending_order = None

        # Phase 2 -- DANACH darf die Strategie die jetzt fertige Bar ansehen.
        target = strategy.generate_signal(bar)
        if target not in (LONG, FLAT, SHORT):
            # z.B. ein vergessenes return (None) -- laut abbrechen statt still nichts tun.
            raise ValueError(f"Ungueltiges Signal {target!r} in Bar {bar.timestamp}")
        # Nur eine ABWEICHUNG vom Ist-Bestand wird zur Order (sonst None). Die Strategie
        # meldet ihr Ziel in jeder Bar; "weiter LONG" bei offenem Long heisst: nichts tun.
        pending_order = make_order(target, position, settings)

    # Eine Order aus der allerletzten Bar bleibt ungefuellt: es gibt keine
    # naechste Bar, zu deren open sie real haette ausgefuehrt werden koennen.
    return fills
