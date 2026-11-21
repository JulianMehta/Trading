"""Kennzahlen eines Backtests: reine Funktionen auf dem Trade-Log.

Eingang ist das Trade-Log als DataFrame (pd.DataFrame(position.trades)), direkt aus dem
Speicher -- NICHT die CSV aus results/, deren Zahlen nur zur Ansicht gerundet sind.
Hier wird nur gerechnet, nichts gedruckt oder gespeichert; das entscheidet das main-File
(main_CVD.py, main_mean_reg.py).
Gebraucht werden nur Spalten des Trade-Logs -> taugt fuer jede Strategie, nicht nur die CVD-Strategie.
"""

import pandas as pd

from strategy.base import LONG, SHORT


# Die drei Helfer bekommen EINE Gewinn-Spalte (gross_pnl oder net_pnl). So steht jede
# Formel nur einmal da und gilt fuer brutto und netto gleich.

def win_rate(pnl: pd.Series) -> float:
    # Anteil der Trades mit Gewinn > 0. mean() auf True/False = Anteil der True;
    # ohne Trades NaN statt Division durch null.
    return (pnl > 0).mean()


def profit_factor(pnl: pd.Series) -> float:
    # Summe der Gewinne / Summe der Verluste (als positive Zahl). > 1 = Gewinne ueberwiegen.
    wins = pnl[pnl > 0].sum()
    losses = -pnl[pnl < 0].sum()
    if losses == 0:
        # Ohne Verlierer gibt es nichts zu teilen: unendlich gut -- oder, ganz ohne
        # Gewinner, gar keine Aussage.
        return float("inf") if wins > 0 else float("nan")
    return wins / losses


def breakeven_rate(pnl: pd.Series) -> float:
    # Welche Trefferquote braeuchte man bei DIESEM Schnitt-Gewinn W und Schnitt-Verlust L,
    # um bei null zu landen? p*W - (1-p)*L = 0  ->  p = L / (W + L).
    # Verlierer = alle Nicht-Gewinner (<= 0), damit jeder Trade genau einer Seite angehoert
    # -- passend zu win_rate. Fehlt eine Seite, ist W oder L NaN -> Ergebnis NaN.
    avg_win = pnl[pnl > 0].mean()
    avg_loss = -pnl[pnl <= 0].mean()
    return avg_loss / (avg_win + avg_loss)


def trade_stats(trades: pd.DataFrame) -> pd.Series:
    # Funktioniert auf JEDER Teilmenge von Trades (alle, nur Long, ein Monat ...).
    # Einheit im Namen, Quoten in Prozent -> die Tabelle erklaert sich selbst.
    gross, net = trades["gross_pnl"], trades["net_pnl"]
    return pd.Series({
        "Trades": len(trades),
        "Trefferquote brutto %": 100 * win_rate(gross),
        "Trefferquote netto %": 100 * win_rate(net),
        "Break-even-Quote brutto %": 100 * breakeven_rate(gross),
        "Break-even-Quote netto %": 100 * breakeven_rate(net),
        "Profit Factor brutto": profit_factor(gross),
        "Profit Factor netto": profit_factor(net),
        # mean() ueberspringt NaN = Trades ohne Stop (ohne Risiko kein R).
        "Schnitt R brutto": trades["gross_r"].mean(),
        "Schnitt R netto": trades["net_r"].mean(),
        "Brutto USD": gross.sum(),
        "Gebuehren USD": trades["fees"].sum(),
        "Netto USD": net.sum(),
    })


def stats_table(trades: pd.DataFrame) -> pd.DataFrame:
    # Dieselben Kennzahlen fuer mehrere Teilmengen nebeneinander, eine Spalte je Teilmenge:
    # so faellt sofort auf, wenn z.B. nur eine Richtung oder nur ein Monat traegt.
    columns = {
        "gesamt": trade_stats(trades),
        "long": trade_stats(trades[trades["direction"] == LONG]),
        "short": trade_stats(trades[trades["direction"] == SHORT]),
    }
    # Monat des EINSTIEGS -- da fiel die Entscheidung (bei Intraday ohnehin derselbe Tag).
    month = trades["entry_time"].dt.strftime("%Y-%m")
    for m in sorted(month.unique()):
        columns[m] = trade_stats(trades[month == m])
    return pd.DataFrame(columns)


def equity_curve(trades: pd.DataFrame, initial_capital: float, start: pd.Timestamp,
                 pnl_column: str = "net_pnl") -> pd.Series:
    # Kontostand nach jedem Trade, zum Zeitpunkt des AUSSTIEGS -- erst dann ist das Geld
    # gebucht (wie position.balance). Dazwischen bleibt er gleich -> eine Treppe.
    after = initial_capital + trades[pnl_column].cumsum()
    after.index = trades["exit_time"]
    # Startpunkt = Startkapital zu Beginn des Tests (start = erster Bar-Zeitstempel). Ohne
    # ihn waere bei einem Verlust im ERSTEN Trade schon der Verluststand der "Hoechststand"
    # und der Drawdown saehe den Verlust nicht.
    first = pd.Series([initial_capital], index=pd.DatetimeIndex([start]))
    return pd.concat([first, after])


def drawdown(equity: pd.Series) -> pd.Series:
    # Abstand zum BISHERIGEN Hoechststand, immer <= 0. cummax = laufendes Maximum: an jeder
    # Stelle nur Werte bis dahin (equity.max() wuerde den Hoechststand der Zukunft nehmen).
    return equity - equity.cummax()


def daily_pnl(trades: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    # Netto-Ergebnis je UTC-Kalendertag, nach Ausstiegstag (da ist es gebucht).
    pnl = trades.groupby(trades["exit_time"].dt.floor("D"))["net_pnl"].sum()
    # ALLE Tage des Tests, Tage ohne Trade = 0. Liesse man sie weg, saehe die Strategie
    # ruhiger aus, als das Konto tatsaechlich war -> Sharpe geschoent.
    days = pd.date_range(start.floor("D"), end.floor("D"), freq="D")
    return pnl.reindex(days, fill_value=0.0)


def sharpe(daily: pd.Series, periods_per_year: int = 365) -> float:
    # Schnitt / Schwankung der Tagesergebnisse, aufs Jahr hochgerechnet: der Schnitt waechst
    # mit der Zahl der Tage, die Schwankung nur mit deren Wurzel -> x Wurzel(365).
    # 365, weil Krypto jeden Tag handelt (Wochenenden sind 0-Tage, s. daily_pnl).
    # In USD statt Rendite: bei fixer Groesse kuerzt sich das Startkapital heraus.
    # Risikofreier Zins = 0 (bei kurzen Tests ueblich).
    std = daily.std()
    if not std > 0:  # keine Schwankung oder zu wenige Tage (NaN) -> keine Aussage
        return float("nan")
    return daily.mean() / std * periods_per_year ** 0.5


def account_stats(trades: pd.DataFrame, initial_capital: float, start: pd.Timestamp,
                  end: pd.Timestamp) -> pd.Series:
    # Kennzahlen des KONTOS ueber die Zeit -- anders als trade_stats nur fuer alle Trades
    # zusammen sinnvoll (ein Drawdown "nur der Shorts" gab es auf keinem echten Konto).
    equity = equity_curve(trades, initial_capital, start)
    dd = drawdown(equity)
    daily = daily_pnl(trades, start, end)
    return pd.Series({
        "Startkapital USD": initial_capital,
        "Endkapital USD": equity.iloc[-1],
        "Rendite %": 100 * (equity.iloc[-1] / initial_capital - 1),
        "Max-Drawdown USD": dd.min(),
        # in % vom jeweiligen Hoechststand, nicht vom Startkapital
        "Max-Drawdown %": 100 * (dd / equity.cummax()).min(),
        "Tage": len(daily),
        "Sharpe (Tage, x Wurzel 365)": sharpe(daily),
    })
