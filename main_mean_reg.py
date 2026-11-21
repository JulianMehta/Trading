"""Einstieg fuer die Mean-Reversion-Tests auf AAPL (1h-Bars von Yahoo).

Die Kontrolle (mean_reg_control) und die Variante mit Groessenfilter (mean_reg_extreme) laufen
auf DENSELBEN Bars -> direkt vergleichbar.

Daten vorher einmal holen:  python -m data_getter.yahoo_getter  dann  python -m data_getter.cleaner
Aufruf aus dem Projekt-Root:  python main_mean_reg.py
"""

import pandas as pd

from analytics.metrics import account_stats, equity_curve, sharpe, stats_table, win_rate
from analytics.visualisation import plot_day_returns, plot_equity
from config.paths import RESULTS_DIR
from config.settings import AAPL_SETTINGS, Settings
from data.loader import load_bars
from data.processor import add_bars_left, add_day_log_return, add_day_open, add_day_vol, add_ny_time
from engine.engine import run_backtest
from main_CVD import format_table
from strategy.mean_reg_control import MeanRegControl
from strategy.mean_reg_extreme import MeanRegExtreme

SYMBOL = "AAPL"
BAR_SIZE = "1h"
MONTHS = [(2025, 11), (2025, 12)] + [(2026, month) for month in range(1, 11)]
VOL_WINDOW = 20  # Tage fuer die uebliche Schwankung (day_vol)
# Extrem ab |Koerper| >= K x day_vol. VOR dem Test aus der Verteilung festgelegt, nicht nach
# dem Ergebnis gewaehlt -- sonst waere der Test geschoent (Optimierung erst mit Out-of-Sample).
K = 1.5


def build_features(bars: pd.DataFrame) -> pd.DataFrame:
    bars = add_ny_time(bars)  # Handelstag = NY-Datum (alle Tages-Features brauchen es)
    bars = add_day_open(bars)
    bars = add_bars_left(bars)
    bars = add_day_log_return(bars)  # braucht day_open
    return add_day_vol(bars, VOL_WINDOW)  # braucht day_log_return


def key_stats(trades: pd.DataFrame) -> pd.DataFrame:
    # Die Zahlen aus der Aufgabe, je brutto (Preisbewegung inkl. Slippage) und netto
    # (zusaetzlich nach Gebuehren). Schnitt und Schwankung stehen dabei, weil Sharpe genau
    # ihr Verhaeltnis ist.
    columns = {}
    for name, column in [("brutto", "gross_pnl"), ("netto", "net_pnl")]:
        pnl = trades[column]
        trade_sharpe = sharpe(pnl, periods_per_year=1)  # pro TRADE: ein Trade = eine Periode
        columns[name] = pd.Series({
            "Trades": len(pnl),
            "Trefferquote %": 100 * win_rate(pnl),
            "Schnitt USD pro Trade": pnl.mean(),
            "Schwankung USD pro Trade": pnl.std(),
            "Sharpe pro Trade": trade_sharpe,
            # Mehr als Zufall? Derselbe Sharpe ist bei 249 Trades belastbarer als bei 35 ->
            # x Wurzel(Trades). Faustregel: erst ab ~2 ist reiner Zufall unwahrscheinlich.
            "t-Wert (Sharpe x Wurzel Trades)": trade_sharpe * len(pnl) ** 0.5,
        })
    return pd.DataFrame(columns)


def report(bars: pd.DataFrame, settings: Settings, trades: pd.DataFrame, name: str,
           description: str) -> str:
    start, end = bars["timestamp"].iloc[0], bars["timestamp"].iloc[-1]
    days = bars["time_ny"].dt.date.nunique()
    # Ohne Stop gibt es kein Risiko in R -> diese Zeilen sind leer und fliegen raus.
    by_side = stats_table(trades)[["gesamt", "long", "short"]].drop(
        index=["Schnitt R brutto", "Schnitt R netto"])
    lines = [
        f"Backtest {name} auf {SYMBOL} -- Lauf vom {pd.Timestamp.now():%Y-%m-%d %H:%M} (lokal)",
        f"Daten:     Yahoo {BAR_SIZE}-Bars | {days} Handelstage, {len(bars):,} Bars | "
        f"{start:%Y-%m-%d %H:%M} bis {end:%Y-%m-%d %H:%M} UTC",
        f"Kosten:    {settings}",
        f"Strategie: {description}",
        "           Einstieg zum open, Ausstieg 30 min vor Schluss (halbe Tage: 90 min, Yahoo hat dort keine letzte halbe Stunde)",
        "",
        "--- Kernzahlen ---",
        format_table(key_stats(trades)),
        "",
        "--- Konto ---",
        format_table(account_stats(trades, settings.initial_capital, start, end).to_frame("gesamt")),
        "(Sharpe hier aus allen Kalendertagen x Wurzel 365, Wochenenden = 0 -> etwa Handelstage x Wurzel 252.)",
        "",
        "--- Trades nach Richtung ---",
        format_table(by_side),
    ]
    return "\n".join(lines)


def comparison(results: dict[str, pd.DataFrame], settings: Settings, start: pd.Timestamp,
               end: pd.Timestamp) -> str:
    # Netto-Kennzahlen aller Strategien nebeneinander, eine Spalte je Strategie.
    columns = {}
    for name, trades in results.items():
        account = account_stats(trades, settings.initial_capital, start, end)
        columns[name] = pd.concat([key_stats(trades)["netto"], pd.Series({
            "Netto USD": trades["net_pnl"].sum(),
            "Max-Drawdown USD": account["Max-Drawdown USD"],
        })])
    lines = [
        f"Vergleich netto auf {SYMBOL} ({start:%Y-%m-%d} bis {end:%Y-%m-%d}), Kosten: {settings}",
        "",
        format_table(pd.DataFrame(columns)),
        "",
        f"mean_reg_extreme: K = {K}, Fenster {VOL_WINDOW} Tage. Handelt in den ersten {VOL_WINDOW} Tagen",
        "nicht (noch keine Schwankung bekannt) -- die Kontrolle schon.",
    ]
    return "\n".join(lines)


def save_results(trades: pd.DataFrame, report_text: str, figure, name: str) -> None:
    trades = trades.copy()
    for col in ["entry_time", "exit_time"]:
        trades[col + "_ny"] = trades[col].dt.tz_convert("America/New_York")
    # Ohne Stop sind stop/target/R immer leer -> weglassen, damit die CSV lesbar bleibt.
    trades = trades.drop(columns=["stop", "target", "gross_r", "net_r"])
    trades.to_csv(RESULTS_DIR / f"{name}_trades.csv", index=False, float_format="%.4f")
    (RESULTS_DIR / f"{name}_report.txt").write_text(report_text + "\n")
    figure.savefig(RESULTS_DIR / f"{name}_equity.png", dpi=150)


if __name__ == "__main__":
    bars = build_features(load_bars(SYMBOL, MONTHS, BAR_SIZE))
    settings = AAPL_SETTINGS
    start, end = bars["timestamp"].iloc[0], bars["timestamp"].iloc[-1]
    RESULTS_DIR.mkdir(exist_ok=True)

    # Verteilung der Tageskoerper: eine Zeile je Tag = seine letzte Bar.
    plot_day_returns(bars[bars["bars_left"] == 0], K).savefig(
        RESULTS_DIR / "mean_reg_day_returns.png", dpi=150)

    # Fuer JEDEN Lauf ein neues Strategie-Objekt: es behaelt seinen Zustand (self.target).
    runs = [
        ("mean_reg_control", MeanRegControl(), "gruene Tageskerze -> naechster Tag short, rote -> long"),
        ("mean_reg_extreme", MeanRegExtreme(k=K),
         f"wie control, aber nur nach Tagen mit |Koerper| >= {K} x Std der letzten {VOL_WINDOW} Tage"),
    ]
    results = {}
    for name, strategy, description in runs:
        trades = pd.DataFrame(run_backtest(bars, strategy, settings).trades)
        if trades.empty:
            print(f"{name}: {len(bars):,} Bars durchlaufen, keine Trades.\n")
            continue
        text = report(bars, settings, trades, name, description)
        print(text + "\n")
        figure = plot_equity(equity_curve(trades, settings.initial_capital, start),
                             equity_curve(trades, settings.initial_capital, start, "gross_pnl"))
        save_results(trades, text, figure, name)
        results[name] = trades

    text = comparison(results, settings, start, end)
    print(text)
    (RESULTS_DIR / "mean_reg_vergleich.txt").write_text(text + "\n")
    print(f"\nBerichte, Trade-Logs und Grafiken gespeichert in {RESULTS_DIR}")
