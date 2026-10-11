"""Die Backtest-Schleife: laeuft Bar fuer Bar durch die Zeit.

Jede Bar hat drei Phasen, immer in dieser Reihenfolge (= zeitliche Reihenfolge in der Bar):
  Phase 1:  die offene Order aus der VORHERIGEN Bar fuellen (zum open DIESER Bar)
  Phase 1b: Stop/Ziel der offenen Position pruefen (greifen INNERHALB der Bar, high/low)
  Phase 2:  die Strategie sieht die fertige Bar und darf ein Signal geben
Dadurch kann ein Signal nie in derselben Bar gefuellt werden, in der es entsteht --
das Lookahead-Verbot steckt in der Form der Schleife, nicht in einer Pruefung,
die man vergessen koennte.

Fluss: Strategie -> Signal -> orders.make_order (Order) -> execution.fill_at_open
(Fill, mit Slippage + Gebuehr) -> position.apply_fill (Bestand, Konto, Trade-Log, Stop/Ziel)
-> in jeder folgenden Bar execution.fill_stop_or_target.
"""

import pandas as pd

from config.settings import Settings
from engine.execution import fill_at_open, fill_stop_or_target
from engine.orders import make_order
from engine.position import Position
from strategy.base import FLAT, LONG, SHORT, Signal, Strategy


def validate_columns(bars: pd.DataFrame, strategy: Strategy) -> None:
    # Column-Contract: VOR dem Lauf pruefen, statt mitten im Lauf (Bar 40.000) mit einem
    # AttributeError abzustuerzen. Woher die Spalten kommen, ist der Engine egal.
    missing = [col for col in strategy.required_columns if col not in bars.columns]
    if missing:
        raise ValueError(f"{type(strategy).__name__} braucht Spalten, die fehlen: {missing}")


def run_backtest(bars: pd.DataFrame, strategy: Strategy, settings: Settings) -> Position:
    validate_columns(bars, strategy)
    # Bestand, Konto und Trade-Log: alles, was ein Fill veraendert, an EINER Stelle.
    position = Position(settings.initial_capital)
    # Die Order "wartet" hier zwischen zwei Schleifendurchlaeufen auf die naechste Bar.
    pending_order = None

    # itertuples statt iterrows: ~13x schneller (gemessen), Zugriff per bar.close.
    # index=False: die Zeilennummer brauchen wir nicht als Feld.
    for bar in bars.itertuples(index=False):
        # Phase 1 -- ZUERST fuellen, was in der vorigen Bar beschlossen wurde.
        if pending_order is not None:
            fill = fill_at_open(pending_order, bar, settings)
            # Position aus dem FILL nachfuehren, nicht aus dem Signal: zaehlen soll, was
            # real geschah. Bei einem Einstieg setzt die Position hier Stop + Ziel.
            position.apply_fill(fill, pending_order.stop, pending_order.reward_risk)
            pending_order = None

        # Phase 1b -- Stop/Ziel liegen an der Boerse und greifen im Lauf der Bar. Nach
        # Phase 1, weil der open zeitlich zuerst kommt: so kann ein Stop schon in der
        # Einstiegs-Bar greifen, und ein Ausstieg zum open schliesst vor jedem Stop.
        if position.stop is not None:  # nur gesetzt, solange eine Position offen ist
            fill = fill_stop_or_target(bar, position.qty, position.stop, position.target, settings)
            if fill is not None:
                position.apply_fill(fill)

        # Phase 2 -- DANACH darf die Strategie die jetzt fertige Bar ansehen. Sie sieht
        # die Position NACH Stop/Ziel -> sie merkt, wenn sie rausgeworfen wurde.
        signal = strategy.generate_signal(bar, position)
        if not isinstance(signal, Signal) or signal.target not in (LONG, FLAT, SHORT):
            # z.B. ein vergessenes return (None) oder noch eine nackte Zahl (alter
            # Vertrag) -- laut abbrechen statt still nichts tun.
            raise ValueError(f"Ungueltiges Signal {signal!r} in Bar {bar.timestamp}")
        # Nur eine ABWEICHUNG vom Ist-Bestand wird zur Order (sonst None). Die Strategie
        # meldet ihr Ziel in jeder Bar; "weiter LONG" bei offenem Long heisst: nichts tun.
        pending_order = make_order(signal, position.qty, settings)

    # Eine Order aus der allerletzten Bar bleibt ungefuellt: es gibt keine
    # naechste Bar, zu deren open sie real haette ausgefuehrt werden koennen. Ebenso
    # landet eine dann noch offene Position nicht im Trade-Log (position.qty != 0).
    return position
