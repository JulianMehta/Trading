"""Grafiken eines Backtests: Funktionen, die eine matplotlib-Figure zurueckgeben.

Hier wird nur gezeichnet, nicht gespeichert -- das entscheidet das main-File (fig.savefig).
Die Figure entsteht direkt ueber Figure() statt ueber pyplot (plt): pyplot merkt sich jede
Grafik global, bis man sie von Hand schliesst; eine direkt erzeugte Figure ist ein
normales Objekt und wird wie jedes andere automatisch aufgeraeumt.
"""

import math
from statistics import NormalDist

import numpy as np
import pandas as pd
from matplotlib.dates import AutoDateLocator, ConciseDateFormatter
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.ticker import MultipleLocator, StrMethodFormatter

from analytics.metrics import drawdown
from strategy.base import LONG

# Farben nach ROLLE, in allen Grafiken gleich: netto ist immer blau, brutto immer orange
# (ein Paar, das auch bei Farbsehschwaeche unterscheidbar bleibt). Grau fuer alles, was
# keine Daten sind -- Text, Achsen, Gitter --, damit nur die Daten auffallen.
NETTO = "#2a78d6"
BRUTTO = "#eb6834"
SURFACE = "#fcfcfb"  # Hintergrund
INK = "#0b0b0b"      # Titel
INK_2 = "#52514e"    # Beschriftungen
MUTED = "#898781"    # Achsen-Zahlen
GRID = "#e1e0d9"     # Gitter: fein, durchgezogen, zurueckhaltend
BASELINE = "#c3c2b7"  # Bezugslinien (Startkapital, Null), Spannen-Band
# Rot/Gruen NUR dort, wo sie wirklich schlecht/gut bedeuten (Stop/Ziel) -- und nie ohne Text.
STOP = "#d03b3b"
TARGET = "#0ca30c"
NY = "America/New_York"


def _style(ax, title: str) -> None:
    # Gemeinsamer, ruhiger Rahmen fuer jedes Feld -- einmal hier statt in jeder Grafik.
    ax.set_facecolor(SURFACE)
    ax.set_title(title, loc="left", color=INK, fontsize=11)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)  # Gitter hinter die Daten
    for side in ["top", "right", "left"]:
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(BASELINE)
    ax.tick_params(colors=MUTED, labelsize=9, length=0)
    ax.yaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))  # 100,000 statt 1e5


def _end_label(ax, series: pd.Series, color: str, text: str) -> None:
    # Punkt in Linienfarbe am Ende + Text daneben in Grau (Text nie in Datenfarbe).
    # Der weisse Ring haelt den Punkt auf der Linie lesbar.
    x, y = series.index[-1], series.iloc[-1]
    ax.plot([x], [y], "o", color=color, markersize=7, markeredgecolor=SURFACE, markeredgewidth=2)
    ax.annotate(f"{text} {y:,.0f}", xy=(x, y), xytext=(8, 0), textcoords="offset points",
                va="center", color=INK_2, fontsize=9)


def plot_equity(equity_net: pd.Series, equity_gross: pd.Series) -> Figure:
    # Oben: Kontostand netto und brutto (= ohne Gebuehren). Der Abstand der beiden Linien
    # IST die Summe der Gebuehren. Unten: Drawdown der Netto-Kurve.
    # Zwei Felder statt zwei y-Achsen in einem: Konto (~100.000) und Drawdown (<= 0) haben
    # ganz andere Groessenordnungen; auf einer gemeinsamen Achse waere einer flach.
    fig = Figure(figsize=(11, 6.5), facecolor=SURFACE, layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True, height_ratios=[2, 1])

    # where="post": ein Wert gilt AB seinem Zeitpunkt bis zum naechsten -- wie das Konto,
    # das sich nur beim Ausstieg aendert.
    top.axhline(equity_net.iloc[0], color=BASELINE, linewidth=1)  # Startkapital
    top.step(equity_gross.index, equity_gross, where="post", color=BRUTTO, linewidth=2,
             label="brutto (ohne Gebuehren)")
    top.step(equity_net.index, equity_net, where="post", color=NETTO, linewidth=2, label="netto")
    _end_label(top, equity_gross, BRUTTO, "brutto")
    _end_label(top, equity_net, NETTO, "netto")
    _style(top, "Kontostand nach jedem Trade (USD)")
    top.legend(loc="lower left", frameon=False, labelcolor=INK_2, fontsize=9)

    dd = drawdown(equity_net)
    bottom.axhline(0, color=BASELINE, linewidth=1)
    bottom.fill_between(dd.index, dd, 0, step="post", color=NETTO, alpha=0.1, linewidth=0)
    bottom.step(dd.index, dd, where="post", color=NETTO, linewidth=2)
    _style(bottom, "Drawdown netto: Abstand zum bisherigen Hoechststand (USD)")
    # Nur EIN Wert beschriftet: der tiefste Punkt.
    low = dd.idxmin()
    bottom.plot([low], [dd[low]], "o", color=NETTO, markersize=7, markeredgecolor=SURFACE,
                markeredgewidth=2)
    bottom.annotate(f"Max {dd[low]:,.0f}", xy=(low, dd[low]), xytext=(8, 0),
                    textcoords="offset points", va="center", color=INK_2, fontsize=9)

    # Datumsachse: setzt Monat/Tag selbst passend und wiederholt nichts Unnoetiges.
    # show_offset=False: sonst stuende unten rechts "2026-Sep" (wegen der Luft rechts) --
    # irrefuehrend; der Zeitraum steht im Bericht.
    locator = AutoDateLocator()
    bottom.xaxis.set_major_locator(locator)
    bottom.xaxis.set_major_formatter(ConciseDateFormatter(locator, show_offset=False))
    # Rechts etwas Luft, damit die Endbeschriftungen ins Bild passen.
    first, last = equity_net.index[0], equity_net.index[-1]
    bottom.set_xlim(first, last + (last - first) * 0.1)
    return fig


def plot_r_histogram(trades: pd.DataFrame, bin_width: float = 0.25) -> Figure:
    # Wie viele Trades landen bei welchem R? Brutto zeigt die Haeufungen bei Stop (~ -1 R)
    # und Ziel (~ +Faktor R); netto ist jeder Trade um SEINE Gebuehr in R nach links
    # verschoben -- bei engem Stop um viel.
    gross, net = trades["gross_r"].dropna(), trades["net_r"].dropna()  # ohne Stop kein R
    # DIESELBEN Fachgrenzen fuer beide, sonst sind die Formen nicht vergleichbar.
    # Faecher UM jedes 1/4 R zentriert (Grenzen um ein halbes Fach verschoben): ein Stop bei
    # -1,0006 R (Slippage) steht dann genau ueber der -1 statt im Fach links daneben.
    low = math.floor(min(gross.min(), net.min()))
    high = math.ceil(max(gross.max(), net.max()))
    edges = np.arange(low - bin_width / 2, high + bin_width, bin_width)

    fig = Figure(figsize=(11, 5), facecolor=SURFACE, layout="constrained")
    ax = fig.subplots()
    ax.axvline(0, color=BASELINE, linewidth=1)
    for values, color, name in [(gross, BRUTTO, "brutto"), (net, NETTO, "netto")]:
        # Erst zaehlen, dann zeichnen: counts[i] = Trades mit edges[i] <= R < edges[i+1].
        counts, _ = np.histogram(values, bins=edges)
        ax.stairs(counts, edges, fill=True, facecolor=(color, 0.1), edgecolor=color,
                  linewidth=2, label=f"{name} ({len(values)} Trades)")
    # Je eine Linie beim Schnitt. Netto liegt nie rechts von brutto (Gebuehren >= 0) ->
    # Netto-Text links der Linie, Brutto-Text rechts: so ueberlappen sie nie.
    for values, color, name, side, dx in [(gross, BRUTTO, "brutto", "left", 6),
                                          (net, NETTO, "netto", "right", -6)]:
        mean = values.mean()
        ax.axvline(mean, color=color, linewidth=1)
        ax.annotate(f"Schnitt {name} {mean:+.2f} R", xy=(mean, 1), xycoords=("data", "axes fraction"),
                    xytext=(dx, -4), textcoords="offset points", ha=side, va="top",
                    color=INK_2, fontsize=9)

    _style(ax, "Verteilung der Trade-Ergebnisse in R (Anzahl Trades je 1/4 R)")
    ax.set_xlabel("R = Ergebnis / Risiko bis zum Stop", color=INK_2, fontsize=9)
    ax.xaxis.set_major_locator(MultipleLocator(1))  # ein Strich je ganzem R
    ax.xaxis.set_major_formatter(StrMethodFormatter("{x:.0f}"))
    ax.legend(loc="center left", frameon=False, labelcolor=INK_2, fontsize=9)
    return fig


def plot_day_returns(daily: pd.DataFrame, k: float) -> Figure:
    # daily = EINE Zeile je Tag (die letzte Bar, bars_left == 0) mit day_log_return und day_vol.
    # Links: wie gross sind Tageskoerper ueberhaupt? Rechts: welche gelten als extrem?
    fig = Figure(figsize=(12, 5), facecolor=SURFACE, layout="constrained")
    left, right = fig.subplots(1, 2)

    # --- Links: Log-Returns in %, daneben eine Normalverteilung gleicher Mitte und Std.
    # Nur BESCHREIBEND (Std des ganzen Jahres) -- gehandelt wird mit day_vol (nur Vergangenheit).
    r = 100 * daily["day_log_return"]
    mean, std = r.mean(), r.std()
    width = 0.5  # % je Fach
    edges = np.arange(math.floor(r.min()) - width, math.ceil(r.max()) + width, width)
    counts, _ = np.histogram(r, bins=edges)
    left.stairs(counts, edges, fill=True, facecolor=(NETTO, 0.1), edgecolor=NETTO, linewidth=2,
                label=f"Tage ({len(r)})")
    # Dichte x Tage x Fachbreite = erwartete Anzahl je Fach -> gleiche Skala wie das Histogramm.
    x = np.linspace(edges[0], edges[-1], 300)
    normal = NormalDist(mean, std)
    left.plot(x, [normal.pdf(v) * len(r) * width for v in x], color=INK_2, linewidth=1,
              label="Normalverteilung")
    # Dicke Raender in Zahlen: wie oft jenseits 3 Std, verglichen mit der Normalverteilung.
    beyond = int(((r - mean).abs() >= 3 * std).sum())
    expected = len(r) * 2 * (1 - NormalDist().cdf(3))
    left.annotate(f"Std {std:.2f} % (Kurve: gleiche Mitte + Std)\n"
                  f"jenseits 3 Std: {beyond} Tage (normal: {expected:.1f})",
                  xy=(0.02, 0.97), xycoords="axes fraction", va="top", color=INK_2, fontsize=9)
    _style(left, "Tageskoerper als Log-Return ln(Schluss/Eroeffnung), in %")
    left.legend(loc="center right", frameon=False, labelcolor=INK_2, fontsize=9)

    # --- Rechts: z = Koerper / Std der letzten 20 Tage. Extreme Tage hervorgehoben, Rest grau.
    z = (daily["day_log_return"] / daily["day_vol"]).dropna()  # Anlaufzeit ohne day_vol faellt weg
    # Dieselbe Regel wie die Strategie (>= k) -> die blauen Faecher SIND die Trade-Tage.
    extreme = z.abs() >= k
    step = 0.25  # k = 1,5 liegt so genau auf einer Fachgrenze
    edges = np.arange(math.floor(z.min()) - step, math.ceil(z.max()) + step, step)
    for values, color, alpha in [(z[~extreme], BASELINE, 0.6), (z[extreme], NETTO, 0.3)]:
        counts, _ = np.histogram(values, bins=edges)
        right.stairs(counts, edges, fill=True, facecolor=(color, alpha), edgecolor=color, linewidth=2)
    for sign in [-1, 1]:
        right.axvline(sign * k, color=INK_2, linewidth=1)
    # Rote Kerze (z < 0) -> naechster Tag long, gruene -> short. Text statt Farbe.
    n_red, n_green = int((z <= -k).sum()), int((z >= k).sum())
    right.annotate(f"rot extrem: {n_red}\n-> long", xy=(-k, 0.97), xycoords=("data", "axes fraction"),
                   xytext=(-6, 0), textcoords="offset points", ha="right", va="top", color=INK_2, fontsize=9)
    right.annotate(f"gruen extrem: {n_green}\n-> short", xy=(k, 0.97), xycoords=("data", "axes fraction"),
                   xytext=(6, 0), textcoords="offset points", ha="left", va="top", color=INK_2, fontsize=9)
    _style(right, f"z = Koerper / Std der letzten 20 Tage (extrem ab |z| >= {k})")
    right.set_xlabel(f"blau = extrem: {int(extreme.sum())} von {len(z)} Tagen  |  "
                     "z = 2: doppelt so gross wie die uebliche Schwankung", color=INK_2, fontsize=9)
    return fig


def _draw_trade(ax, trade) -> None:
    # Stop und Ziel als Linien von Einstieg bis Ausstieg -- so lange lagen sie im Markt.
    if pd.notna(trade.stop):  # Trade ohne Stop: nichts zu zeichnen (im DataFrame NaN statt None)
        ax.hlines(trade.stop, trade.entry_time, trade.exit_time, color=STOP, linewidth=2)
        ax.hlines(trade.target, trade.entry_time, trade.exit_time, color=TARGET, linewidth=2)
    # Richtung ueber die FORM (Dreieck hoch/runter), nicht ueber eine weitere Farbe.
    marker = "^" if trade.direction == LONG else "v"
    ax.plot([trade.entry_time], [trade.entry_price], marker, color=INK, markersize=9,
            markeredgecolor=SURFACE, markeredgewidth=1.5)
    ax.plot([trade.exit_time], [trade.exit_price], "o", color=INK, markersize=6,
            markeredgecolor=SURFACE, markeredgewidth=1.5)
    text = trade.exit_reason if pd.isna(trade.net_r) else f"{trade.exit_reason}, netto {trade.net_r:+.1f} R"
    # Hintergrund in Flaechenfarbe: der Text bleibt lesbar, auch wenn er ueber der Preislinie liegt.
    ax.annotate(text, xy=(trade.exit_time, trade.exit_price), xytext=(6, 0),
                textcoords="offset points", va="center", color=INK_2, fontsize=8,
                bbox=dict(boxstyle="round,pad=0.2", facecolor=SURFACE, edgecolor="none", alpha=0.85))


def plot_trade_day(bars: pd.DataFrame, trades: pd.DataFrame, day: str, start: str, end: str) -> Figure:
    # EIN Tag zum Nachpruefen mit dem Auge: oben Preis + Trades, unten CVD.
    # day = NY-Datum "YYYY-MM-DD"; start/end = NY-Uhrzeit "HH:MM", beide inklusive.
    # "HH:MM" als Text vergleichen klappt, weil alle gleich lang sind ("09:30" < "16:30").
    clock = bars["time_ny"].dt.strftime("%H:%M")
    window = bars[(bars["time_ny"].dt.strftime("%Y-%m-%d") == day) & (clock >= start) & (clock <= end)]
    day_trades = trades[trades["entry_time"].dt.tz_convert(NY).dt.strftime("%Y-%m-%d") == day]

    fig = Figure(figsize=(12, 7), facecolor=SURFACE, layout="constrained")
    top, bottom = fig.subplots(2, 1, sharex=True, height_ratios=[2, 1])
    x = window["time_ny"]

    # Band = Spanne low..high jeder Minute, Linie = close. step="post": der Zeitstempel ist
    # der Bar-START, die Minute fuellt also die Breite BIS zum naechsten Zeitstempel.
    # Erst das Band zeigt, ob ein Docht den Stop beruehrt hat -- die close-Linie allein nicht.
    top.fill_between(x, window["low"], window["high"], step="post", color=BASELINE, alpha=0.6,
                     linewidth=0)
    top.plot(x, window["close"], color=INK_2, linewidth=1)
    for trade in day_trades.itertuples():
        _draw_trade(top, trade)
    _style(top, f"Preis {day} (NY-Zeit) mit {len(day_trades)} Trades")
    # Legende aus Stellvertreter-Symbolen: jede Form/Farbe einmal erklaert, egal wie viele Trades.
    legend = [
        Line2D([], [], color=BASELINE, alpha=0.6, linewidth=6, label="Spanne low-high je Minute"),
        Line2D([], [], color=INK_2, linewidth=1, label="close"),
        Line2D([], [], marker="^", linestyle="", color=INK, label="Einstieg long"),
        Line2D([], [], marker="v", linestyle="", color=INK, label="Einstieg short"),
        Line2D([], [], marker="o", linestyle="", color=INK, markersize=5, label="Ausstieg (Grund, netto R)"),
        Line2D([], [], color=STOP, linewidth=2, label="Stop"),
        Line2D([], [], color=TARGET, linewidth=2, label="Ziel"),
    ]
    top.legend(handles=legend, loc="upper left", bbox_to_anchor=(1.01, 1), frameon=False,
               labelcolor=INK_2, fontsize=9)

    # Gleiche Bildsprache fuer den CVD: Band = Wicks innerhalb der Minute (das, was die
    # Strategie fuer die Absorption sieht), Linie = Stand am Ende der Minute.
    bottom.fill_between(x, window["cvd_low"], window["cvd_high"], step="post", color=BASELINE,
                        alpha=0.6, linewidth=0)
    bottom.plot(x, window["cvd"], color=INK_2, linewidth=1)
    _style(bottom, "CVD (BTC, laeuft seit 00:00 UTC) -- Band = Wicks je Minute")

    # Zeitzone AUSDRUECKLICH: sonst beschriftet matplotlib die Achse in UTC (14:00 statt 10:00).
    locator = AutoDateLocator(tz=NY)
    bottom.xaxis.set_major_locator(locator)
    bottom.xaxis.set_major_formatter(ConciseDateFormatter(locator, tz=NY, show_offset=False))
    bottom.set_xlim(x.iloc[0], x.iloc[-1])
    return fig
