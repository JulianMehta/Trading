"""Engine-Raender auf kuenstlichen Bars (AUDIT.md Abschnitt 3).

Jede Bar ist von Hand gebaut, die erwarteten Preise sind von Hand gerechnet. Die Tests
halten das HEUTIGE Verhalten fest -- auch dort, wo es ein offener Fund ist (F2, F3).
Aendert jemand die Engine, wird das hier sichtbar.
"""

import pandas as pd
import pytest

from config.settings import Settings
from engine.engine import run_backtest
from strategy.base import FLAT, LONG, Signal, Strategy

# Slippage 10 Ticks x 0,01 = 0,10; keine Gebuehr -> Preise leicht nachzurechnen.
SETTINGS = Settings(slippage_ticks=10, fee_rate=0.0)
LONG_STOP_99 = Signal(LONG, stop=99.0, reward_risk=2.0)
OUT = Signal(FLAT)


class ScriptStrategy(Strategy):
    # Spielt eine feste Liste von Signalen ab, eines je Bar -- so bestimmt der TEST, was
    # wann passiert, und prueft nur die Engine.
    required_columns = ["timestamp"]

    def __init__(self, signals):
        self.signals = list(signals)

    def generate_signal(self, bar, position) -> Signal:
        return self.signals.pop(0)


def run(rows, signals):
    # rows: je Bar (open, high, low, close). Bar 0 ist immer die Signal-Bar bei 100.
    bars = pd.DataFrame(rows, columns=["open", "high", "low", "close"])
    bars["timestamp"] = pd.date_range("2026-01-01", periods=len(rows), freq="1min", tz="UTC")
    return run_backtest(bars, ScriptStrategy(signals), SETTINGS)


FLAT_BAR = (100, 100, 100, 100)
ENTRY_BAR = (100, 100.5, 99.9, 100.2)  # Fill 100,10 -> Risiko 1,10 -> Ziel 102,30


def test_signal_wird_erst_in_der_naechsten_bar_gefuellt():
    position = run([FLAT_BAR, ENTRY_BAR, (100.2, 103, 100.1, 103), FLAT_BAR],
                   [LONG_STOP_99, LONG_STOP_99, OUT, OUT])
    trade = position.trades[0]
    assert trade.entry_time == pd.Timestamp("2026-01-01 00:01", tz="UTC")  # Bar 1, nicht Bar 0
    assert abs(trade.entry_price - 100.10) < 1e-6  # open der Bar 1 + Slippage
    assert trade.exit_reason == "ziel" and abs(trade.exit_price - 102.30) < 1e-6


def test_stop_und_ziel_in_derselben_bar_stop_gewinnt():
    position = run([FLAT_BAR, ENTRY_BAR, (100.2, 110, 90, 100), FLAT_BAR],
                   [LONG_STOP_99, LONG_STOP_99, OUT, OUT])
    trade = position.trades[0]
    assert trade.exit_reason == "stop"
    assert abs(trade.exit_price - 98.90) < 1e-6  # Stop 99 - Slippage


def test_stop_und_ziel_schon_in_der_einstiegs_bar():
    position = run([FLAT_BAR, (100, 110, 90, 100), FLAT_BAR], [LONG_STOP_99, OUT, OUT])
    trade = position.trades[0]
    assert trade.exit_reason == "stop" and trade.entry_time == trade.exit_time


def test_gap_unter_den_stop_fuellt_zum_schlechteren_open():
    position = run([FLAT_BAR, ENTRY_BAR, (95, 96, 94, 95), FLAT_BAR],
                   [LONG_STOP_99, LONG_STOP_99, OUT, OUT])
    trade = position.trades[0]
    assert trade.exit_reason == "stop"
    assert abs(trade.exit_price - 94.90) < 1e-6  # open 95 - Slippage, NICHT der Stop 99


def test_gap_ueber_das_ziel_fuellt_nur_zum_ziel():
    # F8: konservativ -- real bekaeme die Limit-Order den besseren open (105).
    position = run([FLAT_BAR, ENTRY_BAR, (105, 106, 104.5, 105), FLAT_BAR],
                   [LONG_STOP_99, LONG_STOP_99, OUT, OUT])
    assert abs(position.trades[0].exit_price - 102.30) < 1e-6


def test_einstiegs_bar_oeffnet_unter_dem_stop_bricht_ab():
    # F2: laut statt still. Soll das einmal "Order nicht ausfuehren" werden, aendert sich
    # dieser Test bewusst mit.
    with pytest.raises(ValueError, match="Verlustseite"):
        run([FLAT_BAR, (98, 98.5, 97, 98), FLAT_BAR], [LONG_STOP_99, OUT, OUT])


def test_signal_in_der_letzten_bar_bleibt_ungefuellt():
    position = run([FLAT_BAR, FLAT_BAR], [OUT, Signal(LONG)])
    assert position.trades == [] and position.qty == 0


def test_offene_position_am_ende_steht_nicht_im_trade_log():
    # F3: der unrealisierte Gewinn (+19,90) fehlt im Konto. Wer an Fenstergrenzen schneidet,
    # MUSS position.qty pruefen (macht spaeter optimization.search.run_trial).
    position = run([FLAT_BAR, FLAT_BAR, (100, 120, 100, 120)], [Signal(LONG)] * 3)
    assert position.trades == [] and position.qty == 1.0
    assert position.balance == SETTINGS.initial_capital
