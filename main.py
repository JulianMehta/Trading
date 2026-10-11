"""Einstieg: verdrahtet Daten + Features + Strategie + Engine (+ spaeter analytics).

Aufruf aus dem Projekt-Root:  python main.py
"""

import pandas as pd

from config.paths import RESULTS_DIR
from config.settings import Settings
from data.loader import load_bars
from data.processor import (add_5m_so_far, add_cvd_wicks, add_ny_time, add_prev_close,
                            add_swings, add_trend, attach_5m, resample_5m)
from engine.engine import run_backtest
from strategy.strategy_01 import Strategy01

SYMBOL = "BTCUSDT"
MONTHS = [(2026, 7), (2026, 8)]

# 5m-Spalten, die strategy_01 auf den 1m-Bars braucht (dort mit Praefix m5_).
M5_COLUMNS = ["trend", "swing_high", "swing_high_cvd", "swing_low", "swing_low_cvd", "swing_start"]


def build_features(bars: pd.DataFrame) -> pd.DataFrame:
    # Reihenfolge zaehlt: resample_5m braucht die CVD-Wicks, und attach_5m ist die
    # EINZIGE Stelle, an der 5m-Werte auf die 1m-Bars kommen (Lookahead-Schutz).
    bars = add_cvd_wicks(bars)
    bars = add_ny_time(bars)
    bars = add_swings(bars)  # 1m-Swings: Entry-Referenz
    bars = add_prev_close(bars)  # Entry nur bei FRISCHEM Durchbruch der Referenz
    bars = add_5m_so_far(bars)  # Stop: Extrem der 5m-Kerze der Absorption bis zum Entry
    bars_5m = add_trend(add_swings(resample_5m(bars)))
    return attach_5m(bars, bars_5m, M5_COLUMNS)


def save_logs(trades: pd.DataFrame, events: pd.DataFrame) -> None:
    # Zum Anschauen, z.B. in VS Code. Gerechnet wird in UTC (kanonisch); die Strategie denkt
    # aber in NY-Zeit -> zusaetzlich *_ny-Spalten, damit man nicht im Kopf umrechnen muss.
    RESULTS_DIR.mkdir(exist_ok=True)
    trades = trades.copy()
    for col in ["entry_time", "exit_time"]:
        trades[col + "_ny"] = trades[col].dt.tz_convert("America/New_York")
    events = events.copy()
    events["timestamp_ny"] = events["timestamp"].dt.tz_convert("America/New_York")
    # Nur fuer die Ansicht gerundet (sonst steht da -164.1999999999971); gerechnet wird ungerundet.
    trades.to_csv(RESULTS_DIR / "strategy01_trades.csv", index=False, float_format="%.4f")
    events.to_csv(RESULTS_DIR / "strategy01_events.csv", index=False, float_format="%.4f")


if __name__ == "__main__":
    bars = build_features(load_bars(SYMBOL, MONTHS))
    settings = Settings()
    # Fuer JEDEN Lauf ein neues Objekt: es behaelt seinen Zustand. tick_size aus den
    # Settings, damit Stop-Abstand und Engine dasselbe Instrument meinen.
    strategy = Strategy01(tick_size=settings.tick_size)
    position = run_backtest(bars, strategy, settings)

    trades = position.trades
    gross = sum(t.gross_pnl for t in trades)
    fees = sum(t.fees for t in trades)
    winners = sum(t.net_pnl > 0 for t in trades)
    print(f"{len(bars):,} Bars durchlaufen, {len(trades)} Trades, davon {winners} netto im Plus.")
    print(f"Brutto {gross:+,.2f} USD - Gebuehren {fees:,.2f} USD = netto {gross - fees:+,.2f} USD.")
    print(f"Konto: {settings.initial_capital:,.2f} -> {position.balance:,.2f} USD.")
    if trades:
        reasons = pd.Series([t.exit_reason for t in trades]).value_counts()
        print("Ausstiege: " + ", ".join(f"{reason} {n}" for reason, n in reasons.items()))
        # Mittelwert in R = was ein Trade im Schnitt bringt, in Einheiten des eigenen Risikos.
        # (Trades ohne Stop haben kein R -> nicht mitzaehlen.)
        with_r = [t for t in trades if t.net_r is not None]
        if with_r:
            gross_r = sum(t.gross_r for t in with_r) / len(with_r)
            net_r = sum(t.net_r for t in with_r) / len(with_r)
            print(f"Im Schnitt pro Trade: brutto {gross_r:+.2f} R, netto {net_r:+.2f} R.")

    events = pd.DataFrame(strategy.events)
    if not events.empty:
        print(events["event"].value_counts().to_string())
    if trades and not events.empty:
        save_logs(pd.DataFrame(trades), events)
        print(f"Trade-Log und Event-Log gespeichert in {RESULTS_DIR}")
