"""Praefix-Tests: JEDE Feature-Funktion aus data/processor.py muss kausal sein.

Jeder Eintrag unten ist eine Funktion samt der Vorstufen, die sie braucht. Die Vorstufen
laufen mit durch den Test -- faellt z.B. add_swings durch, add_cvd_wicks aber nicht, liegt
der Fehler in add_swings.
"""

import numpy as np
import pytest

import main
import main_mean_reg
from data import processor as p
from tests.control_strategies import add_next_close
from tests.prefix import prefix_mismatches

DAY, MONTH = 1440, 44_640  # Minuten je Tag / im Juli (31 Tage)

# BTC (1m): Features der Strategy01. Die 5m-Eintraege geben den 5m-DataFrame zurueck.
BTC_BUILDS = {
    "add_delta": p.add_delta,
    "add_cvd": p.add_cvd,
    "add_cvd_wicks": p.add_cvd_wicks,
    "add_prev_close": p.add_prev_close,
    "add_5m_so_far": p.add_5m_so_far,
    "add_ny_time": p.add_ny_time,
    "add_swings_1m": lambda bars: p.add_swings(p.add_cvd_wicks(bars)),
    "resample_5m": lambda bars: p.resample_5m(p.add_cvd_wicks(bars)),
    "add_swings_5m": lambda bars: p.add_swings(p.resample_5m(p.add_cvd_wicks(bars))),
    "add_trend_5m": lambda bars: p.add_trend(p.add_swings(p.resample_5m(p.add_cvd_wicks(bars)))),
    # Die ganze Kette inkl. attach_5m, genau so wie main.py sie baut.
    "attach_5m_ganze_kette": main.build_features,
}

# AAPL (1h): Tages-Features der MeanReg-Strategien. add_bars_left fehlt hier ABSICHTLICH:
# es ist die dokumentierte Ausnahme und hat unten seinen eigenen Test.
AAPL_BUILDS = {
    "add_ny_time": p.add_ny_time,
    "add_day_open": lambda bars: p.add_day_open(p.add_ny_time(bars)),
    "add_day_log_return": lambda bars: p.add_day_log_return(p.add_day_open(p.add_ny_time(bars))),
    "add_day_vol": lambda bars: p.add_day_vol(
        p.add_day_log_return(p.add_day_open(p.add_ny_time(bars)))),
}


def btc_cuts(n_bars: int) -> list[int]:
    # Die Raender, an denen Fehler typischerweise sitzen: Datenanfang, mitten in der ersten
    # 5m-Kerze, Tages- und Monatsgrenze, Datenende. Dazu 40 zufaellige Schnitte (fester Seed
    # -> jeder Lauf prueft dasselbe), die fast alle mitten in Tag und 5m-Kerze liegen.
    edges = [5, 6, 7, 9, 10, 11, DAY - 1, DAY, DAY + 1, DAY + 3, DAY + 4, DAY + 5,
             MONTH - 1, MONTH, MONTH + 1, MONTH + 3, n_bars - 4, n_bars - 3, n_bars - 2, n_bars - 1]
    random_cuts = np.random.default_rng(0).integers(20, n_bars, 40).tolist()
    return sorted(set(edges + random_cuts))


@pytest.mark.parametrize("name", BTC_BUILDS)
def test_btc_feature_ist_kausal(btc_bars, name):
    mismatches = prefix_mismatches(BTC_BUILDS[name], btc_bars, btc_cuts(len(btc_bars)))
    assert mismatches == {}, f"{name}: Spalten aendern sich, wenn man die Zukunft abschneidet"


def test_btc_ganze_kette_jeder_schnitt_der_ersten_drei_tage(btc_bars):
    # 60 Schnitte ueber zwei Monate finden nur Lookahead, der OFT zuschlaegt. Seltener
    # Lookahead rutscht durch: eine Mutation in add_swings (Hoch inkl. SPAETERER Dojis)
    # aenderte nur 4 von 20.443 Swing-Highs -- kein Schnitt traf genau die Bar davor.
    # Deshalb hier JEDER Schnitt, dafuer nur auf drei Tagen (~30 s). Kein Beweis fuer alle
    # Daten, aber jede Bar dieser drei Tage war einmal "die letzte bekannte".
    three_days = btc_bars.iloc[:3 * DAY]
    mismatches = prefix_mismatches(main.build_features, three_days, range(5, len(three_days)))
    assert mismatches == {}


@pytest.mark.parametrize("name", AAPL_BUILDS)
def test_aapl_feature_ist_kausal(aapl_bars, name):
    # Nur 1742 Bars -> JEDEN moeglichen Schnitt pruefen, nicht nur eine Auswahl.
    mismatches = prefix_mismatches(AAPL_BUILDS[name], aapl_bars, range(1, len(aapl_bars) + 1))
    assert mismatches == {}, f"{name}: Spalten aendern sich, wenn man die Zukunft abschneidet"


def test_bars_left_ist_nur_an_tagesenden_kausal(aapl_bars):
    # Die EINE erlaubte Ausnahme (Begruendung in processor.add_bars_left). Der Test haelt
    # fest, wie weit sie reicht: schneidet man an einem Tagesende, stimmt alles -- deshalb
    # duerfen Walk-Forward-Fenster nur an Tagesgrenzen enden. Mitten im Tag stimmt es nie.
    full = main_mean_reg.build_features(aapl_bars)
    day_ends = set((full.index[full["bars_left"] == 0] + 1).tolist())
    all_cuts = range(1, len(aapl_bars) + 1)

    mismatches = prefix_mismatches(main_mean_reg.build_features, aapl_bars, all_cuts)
    assert set(mismatches) == {"bars_left"}  # keine andere Spalte darf abweichen
    assert set(mismatches["bars_left"]) == set(all_cuts) - day_ends


def test_bars_left_haengt_nur_am_boersenkalender(aapl_bars):
    # Die Ausnahme ist nur erlaubt, weil die Bar-Zahl eines Tages VORHER feststeht. Das gilt,
    # solange jeder Tag 7 Bars hat -- ausser an planmaessigen halben Boersentagen. Kommt ein
    # Tag mit zufaellig fehlender Bar dazu, wird dieser Test rot (dann wuesste die Strategie
    # per bars_left vorab von der Luecke). Neue halbe Tage hier bewusst von Hand eintragen.
    known_half_days = {"2025-11-28": 3, "2025-12-24": 3}
    bars = p.add_ny_time(aapl_bars)
    per_day = bars.groupby(bars["time_ny"].dt.strftime("%Y-%m-%d")).size()
    assert per_day[per_day != 7].to_dict() == known_half_days


def test_praefix_test_meldet_den_kanarienvogel(aapl_bars):
    # Beweist, dass der Praefix-Test Lookahead ueberhaupt FINDEN kann: die absichtlich
    # verbotene Spalte muss bei jedem Schnitt auffallen (ausser dem letzten = ganze Daten).
    cuts = range(1, len(aapl_bars) + 1)
    mismatches = prefix_mismatches(add_next_close, aapl_bars, cuts)
    assert mismatches == {"next_close": list(range(1, len(aapl_bars)))}
