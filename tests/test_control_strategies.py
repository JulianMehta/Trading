"""Zufallsstrategie und Kanarienvogel gegen die echte Engine.

Statistik in einem Satz: Der Schnitt aus n Werten schwankt um den wahren Wert mit dem
Standardfehler  std / Wurzel(n).  t = (Schnitt - Erwartung) / Standardfehler sagt, wie viele
Standardfehler der Schnitt daneben liegt. |t| < 3 = mit der Erwartung vereinbar.
"""

import pandas as pd

from config.settings import AAPL_SETTINGS, Settings
from engine.engine import run_backtest
from tests.control_strategies import CheatStrategy, RandomStrategy, add_next_close

SEEDS = range(200)


def random_trades(bars, settings: Settings) -> pd.DataFrame:
    # Fuer JEDEN Seed ein neues Strategie-Objekt (es haelt Zustand). Alle Trades untereinander.
    logs = []
    for seed in SEEDS:
        position = run_backtest(bars, RandomStrategy(seed, p_trade=0.1, hold_bars=3), settings)
        logs.append(pd.DataFrame(position.trades).assign(seed=seed))
    return pd.concat(logs, ignore_index=True)


def t_value(values: pd.Series, expected: float) -> float:
    standard_error = values.std() / len(values) ** 0.5
    return (values.mean() - expected) / standard_error


def test_zufall_ohne_kosten_ist_brutto_null(aapl_bars):
    # Ohne Slippage und Gebuehr darf eine Muenzwurf-Strategie im Schnitt nichts verdienen.
    # Ein klares Plus hiesse: die Engine fuellt irgendwo zu guenstig (z.B. in der Signal-Bar).
    free = Settings(qty=100.0, slippage_ticks=0, fee_rate=0.0, fee_per_fill=0.0)
    trades = random_trades(aapl_bars, free)
    assert len(trades) > 20_000  # genug Trades, damit der Test ueberhaupt etwas merkt
    assert abs(t_value(trades["gross_pnl"], expected=0.0)) < 3
    assert (trades["net_pnl"] - trades["gross_pnl"]).abs().max() < 1e-9  # keine Kosten -> gleich


def test_zufall_mit_kosten_verliert_genau_die_kosten(aapl_bars):
    s = AAPL_SETTINGS
    free = Settings(qty=s.qty, slippage_ticks=0, fee_rate=0.0, fee_per_fill=0.0)
    without = random_trades(aapl_bars, free)
    with_costs = random_trades(aapl_bars, s)
    # Die Zufallsstrategie schaut nie auf Preise -> gleicher Seed = dieselben Trades, mit
    # und ohne Kosten. Darum laesst sich Trade fuer Trade STRENG vergleichen. (Ein Vergleich
    # der Schnitte waere zu grob: das Rauschen von ~2 USD je Trade verdeckt 4 USD Slippage
    # kaum -- eine Mutation "Slippage zu unseren Gunsten" hat diesen Test so ueberlebt.)
    assert (with_costs["entry_time"] == without["entry_time"]).all()
    # gross_pnl enthaelt die Slippage (sie steckt im Fill-Preis): je Trade 2 Fills, jeder
    # slippage_ticks x tick_size x Menge schlechter.
    slippage_per_trade = 2 * s.slippage_ticks * s.tick_size * s.qty
    slippage_paid = without["gross_pnl"] - with_costs["gross_pnl"]
    assert (slippage_paid - slippage_per_trade).abs().max() < 1e-6
    # Netto = Brutto - Gebuehren, und die Gebuehr ist hier fest: 2 Fills x fee_per_fill.
    fees = with_costs["gross_pnl"] - with_costs["net_pnl"]
    assert (fees - 2 * s.fee_per_fill).abs().max() < 1e-9


def test_kanarienvogel_sieht_traumhaft_aus(aapl_bars):
    # Gegenprobe zum Zufall: MIT Blick in die Zukunft muss das Ergebnis absurd gut sein --
    # auch netto, nach echten Kosten. (Auf BTC 1m gilt das nur brutto: dort frisst die
    # Gebuehr selbst perfektes Wissen ueber die naechste Minute, s. AUDIT.md F4.)
    bars = add_next_close(aapl_bars)
    trades = pd.DataFrame(run_backtest(bars, CheatStrategy(), AAPL_SETTINGS).trades)
    win_rate = (trades["net_pnl"] > 0).mean()
    assert win_rate > 0.8
    assert t_value(trades["net_pnl"], expected=0.0) > 10
