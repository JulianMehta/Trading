"""Einstieg: verdrahtet Daten + Features + Strategie + Engine + analytics.

Aufruf aus dem Projekt-Root:  python main.py
"""

import pandas as pd
from matplotlib.figure import Figure

from analytics.metrics import account_stats, equity_curve, stats_table
from analytics.visualisation import plot_equity, plot_r_histogram, plot_trade_day
from config.paths import RESULTS_DIR
from config.settings import Settings
from data.loader import load_bars
from data.processor import (add_5m_so_far, add_cvd_wicks, add_ny_time, add_prev_close,
                            add_swings, add_trend, attach_5m, resample_5m)
from engine.engine import run_backtest
from strategy.strategy_01 import Strategy01

SYMBOL = "BTCUSDT"
MONTHS = [(2026, 7), (2026, 8)]

# Tag fuer den Tages-Chart (NY-Datum) und das gezeigte Fenster (NY-Zeit = Session).
# 2026-07-02: in 6f Minute fuer Minute nachgerechnet -> Abgleich mit Bekanntem.
PLOT_DAY = "2026-07-02"
PLOT_WINDOW = ("09:30", "16:30")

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


# Zaehler zeigt der Bericht ohne Nachkommastellen, alles andere (USD, %, R, Faktoren) mit 2.
COUNT_ROWS = ["Trades", "Tage"]


def format_table(table: pd.DataFrame) -> str:
    # Nur fuer die Anzeige: metrics liefert ungerundete Zahlen. Eine Tabelle mit gemischten
    # Zahlen ist komplett float (Trades = 114.0) -> Zaehler-Zeilen hier wieder ganzzahlig.
    # Zeile fuer Zeile neu aufbauen statt nachtraeglich Zeilen zu ueberschreiben: das
    # scheitert in pandas 3 an dessen internem Text-Format.
    rows = {}
    for name, values in table.iterrows():
        digits = 0 if name in COUNT_ROWS else 2
        rows[name] = values.map(lambda v: f"{v:,.{digits}f}")
    return pd.DataFrame.from_dict(rows, orient="index").to_string()


def report(bars: pd.DataFrame, settings: Settings, strategy: Strategy01,
           trades: pd.DataFrame, events: pd.DataFrame) -> str:
    # Der ganze Bericht als EIN Text: main druckt ihn und speichert ihn wortgleich.
    # Der Kopf haelt fest, WOMIT die Zahlen entstanden sind -- ohne ihn ist "-15.640 USD"
    # spaeter wertlos (welche Gebuehr? welcher Faktor? welche Monate?).
    start, end = bars["timestamp"].iloc[0], bars["timestamp"].iloc[-1]
    months = ", ".join(f"{year}-{month:02d}" for year, month in MONTHS)
    lines = [
        f"Backtest Strategy01 auf {SYMBOL} -- Lauf vom {pd.Timestamp.now():%Y-%m-%d %H:%M} (lokal)",
        f"Daten:     {months} | {len(bars):,} Bars | {start:%Y-%m-%d %H:%M} bis {end:%Y-%m-%d %H:%M} UTC",
        f"Kosten:    {settings}",  # eine dataclass schreibt sich selbst als Settings(...)
        f"Strategie: Strategy01(tick_size={strategy.tick_size}, reward_risk={strategy.reward_risk}, "
        f"trade_weekends={strategy.trade_weekends})",
        "",
        "--- Konto ---",
        format_table(account_stats(trades, settings.initial_capital, start, end).to_frame("gesamt")),
        "(Sharpe aus allen Kalendertagen inkl. Tage ohne Trade; aus wenigen Monaten nur grob.)",
        "",
        "--- Trades ---",
        format_table(stats_table(trades)),
        "",
        "--- Ausstiege ---",
        trades["exit_reason"].value_counts().to_string(),
        "",
        "--- Events der Strategie ---",
        events["event"].value_counts().to_string(),
    ]
    return "\n".join(lines)


def make_figures(bars: pd.DataFrame, settings: Settings, trades: pd.DataFrame) -> dict[str, Figure]:
    # Dateiname -> Grafik. main entscheidet hier, WAS gezeichnet wird; visualisation nur, WIE.
    start = bars["timestamp"].iloc[0]
    equity_net = equity_curve(trades, settings.initial_capital, start)
    equity_gross = equity_curve(trades, settings.initial_capital, start, "gross_pnl")
    return {
        "strategy01_equity.png": plot_equity(equity_net, equity_gross),
        "strategy01_r.png": plot_r_histogram(trades),
        f"strategy01_day_{PLOT_DAY}.png": plot_trade_day(bars, trades, PLOT_DAY, *PLOT_WINDOW),
    }


def save_results(trades: pd.DataFrame, events: pd.DataFrame, report_text: str,
                 figures: dict[str, Figure]) -> None:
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
    (RESULTS_DIR / "strategy01_report.txt").write_text(report_text + "\n")
    for name, fig in figures.items():
        fig.savefig(RESULTS_DIR / name, dpi=150)


if __name__ == "__main__":
    bars = build_features(load_bars(SYMBOL, MONTHS))
    settings = Settings()
    # Fuer JEDEN Lauf ein neues Objekt: es behaelt seinen Zustand. tick_size aus den
    # Settings, damit Stop-Abstand und Engine dasselbe Instrument meinen.
    strategy = Strategy01(tick_size=settings.tick_size)
    position = run_backtest(bars, strategy, settings)

    trades = pd.DataFrame(position.trades)
    events = pd.DataFrame(strategy.events)
    # Ohne Trades gibt es nichts auszuwerten (und das leere Log haette nicht mal Spalten).
    if trades.empty:
        print(f"{len(bars):,} Bars durchlaufen, keine Trades.")
    else:
        text = report(bars, settings, strategy, trades, events)
        print(text)
        save_results(trades, events, text, make_figures(bars, settings, trades))
        print(f"\nBericht, Trade-Log, Event-Log und Grafiken gespeichert in {RESULTS_DIR}")
