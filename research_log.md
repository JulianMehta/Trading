# research_log.md — Forschungs-Logbuch

Dauerhafte Stelle für ERGEBNISSE (in git). `results/` wird bei jedem Lauf überschrieben;
hierher kommt nur, was man später wiederfinden will.

Regeln:
- Ein Eintrag pro WICHTIGEM Lauf, von Hand. Neuester Eintrag oben.
- Zahlen aus `results/cvd_report.txt` (bis 2026-11-21: `strategy01_report.txt`) übernehmen (nicht nachrechnen, nicht runden
  „nach Gefühl“). Konfiguration immer mit angeben — eine Zahl ohne Konfiguration ist wertlos.
- Trennen: **gemessen** (Zahlen) / **Erkenntnis** (was die Zahlen bedeuten) / **offene Fragen**.
- Ideen sind keine Entscheidungen: jede Parameter-Änderung, die AUF DIESEN Daten gefunden
  wird, ist in-sample → erst mit Out-of-Sample-Test (Schritt 8) glauben.

Vorlage:
```
## JJJJ-MM-TT — Titel
Code-Stand: …  |  Daten: …  |  Kosten: Settings(…)  |  Strategie: CVD(…)
Gemessen: …
Erkenntnis: …
Offene Fragen: …
```

---

## 2026-11-16 — Lookahead-Audit (erster Anlauf Schritt 8): kein Lookahead, 9 Funde

Nachgetragen 2026-11-21. Der Code dieses Anlaufs (AUDIT.md, tests/, Spec.md) wurde beim
Neustart von Schritt 8 gelöscht und ist im Branch `archiv/step8-v1` gesichert. Hier steht
nur, was davon als Wissen bleibt.
Code-Stand: main 95c75a7.  |  Daten: BTCUSDT 1m Jul+Aug 2026, AAPL 1h 2025-11 bis 2026-10.

**Gemessen:**
- Präfix-Test (Feature auf den ersten N Bars == erste N Werte auf allen Bars): alle
  Features kausal. Einzige Abweichung: `bars_left`, und nur bei Schnitten mitten im Tag
  (die dokumentierte Ausnahme). Eine absichtlich verbotene Spalte `close.shift(-1)` fiel
  bei jedem Schnitt auf → der Test kann Lookahead erkennen.
- `attach_5m`: In den Minuten 0–3 einer 5m-Kerze ist die VORIGE Kerze sichtbar, erst ab
  Minute 4 die eigene.
- Yahoo: Zeitstempel = Bar-Start, `Adj Close == Close` (unangepasst), kein Split im Zeitraum.
- Zufallsstrategie ohne Kosten: brutto ≈ 0 (|t| ≈ 1 auf BTC und AAPL).
- Kanarienvogel auf AAPL 1h: 597 Trades, 89 % Treffer netto, t = 15,2.

**Funde** (Code nicht geändert, Entscheidungen offen):

| Nr. | Fund | Risiko |
|---|---|---|
| F1 | AAPL-Holdout 2026-08…10 wurde schon angesehen (Eintrag unten) | hoch (für die Aussagekraft) |
| F2 | Öffnet die Einstiegs-Bar jenseits des Stops → `ValueError` in `Position._open`. Einzellauf: gut (laut). Parameter-Suche: bricht mittendrin ab | mittel |
| F3 | Eine am Datenende offene Position fehlt im Trade-Log und im Kontostand (Ende von `run_backtest`) | mittel |
| F4 | Der Kanarienvogel verliert auf BTC 1m netto (Eintrag unten) → Lookahead-Tests dort nur brutto | mittel |
| F5 | `add_bars_left` zählt Zeilen statt Börsenkalender; heute folgenlos (nur 2 planmäßige halbe Tage) | niedrig |
| F6 | Sehr kleiner Stop-Abstand bläht R auf → Zielgrößen in USD, nicht in R | niedrig |
| F7 | Yahoo: 8 Bars mit Volumen 0; an halben Tagen fehlt die letzte halbe Stunde | niedrig |
| F8 | Gap über das Ziel wird zum Ziel gefüllt, nicht zum besseren open | niedrig (konservativ) |
| F9 | Auswahl-Bias: AAPL und die 2 BTC-Monate sind rückblickend gewählt | nur benannt |

**Erkenntnis:**
1. Die Engine füllt nie in der Signal-Bar: der Schutz durch die Phasen-Reihenfolge hält.
2. Für den Optimierer zählen die Ränder: F2 und F3 kommen in den Einzelläufen nicht vor,
   werden aber wahrscheinlich, sobald man in viele Fenster schneidet.
3. `gross_pnl` enthält die Slippage (sie steckt im Fill-Preis). „Brutto ≈ 0“ für eine
   Zufallsstrategie gilt deshalb nur mit `slippage_ticks=0`.
4. MeanRegControl entscheidet am Vorabend für den nächsten Tag → ein frisches
   Strategie-Objekt am Anfang eines Test-Fensters verpasst dessen ersten Tag.

**Offene Fragen:**
- F2: Die Order in diesem Fall verwerfen (wie eine von der Börse abgelehnte) und mitzählen?
  Das ändert Engine-Code → Julians Entscheidung.
- Ein Präfix-Test mit Stichproben findet seltenen Lookahead nicht sicher: eine absichtlich
  eingebaute Mutation in `add_swings` änderte nur 4 von 20.443 Swings und rutschte durch.
  Wie dicht muss der Test im Neubau schneiden?

## 2026-11-16 — Kanarienvogel auf BTC 1m: perfekte Voraussicht verliert netto

Code-Stand: Modul A (Audit, erster Anlauf). CheatStrategy aus `tests/control_strategies.py`
(gelöscht, im Branch `archiv/step8-v1`).
Daten: BTCUSDT 2026-07 + 2026-08, 89.280 1m-Bars.
Kosten: Settings(initial_capital=100000.0, qty=1.0, tick_size=0.01, slippage_ticks=10, fee_rate=0.001).
Strategie: CheatStrategy — KEINE handelbare Strategie. Sie liest absichtlich den Schluss der
NÄCHSTEN Minute (`close.shift(-1)`) und geht in dessen Richtung. Fill wie immer zum open der
Folge-Bar.

**Gemessen:**

| | |
|---|---|
| Trades | 29.444 |
| Trefferquote netto | 5,0 % |
| Ergebnis brutto (inkl. Slippage) | +1.199.597 USD (≈ +40,7 USD je Trade) |
| Gebühren | ≈ 133 USD je Trade (0,1 % × 2 Fills ≈ 0,2 % des Handelswerts) |
| Ergebnis netto | −2.717.752 USD (≈ −92,3 USD je Trade) |

**Erkenntnis:**
1. Wer die nächste Minute KENNT, verdient brutto etwa 41 USD je Trade und zahlt 133 USD
   Gebühr. Die Kosten sind gut dreimal so groß wie die Bewegung, die auf dieser Zeitebene
   mit perfektem Wissen zu holen ist.
2. Für Strategy01 heißt das: Bei 0,1 % Taker-Gebühr ist die Hürde je Trade ≈ 133 USD. Die
   Baseline holt brutto −3,6 USD je Trade (−408,73 / 114). Kein Parameter-Tuning schließt
   eine Lücke von 133 USD je Trade — die Optimierung (Schritt 8) kann auf BTC-Spot mit
   diesem Kostenmodell nur „weniger schlecht“ finden, nicht „profitabel“.
3. Einschränkung: Der Kanarienvogel hält nur eine bis wenige Minuten. Strategy01 hält länger
   (Median 6–9 min) und zielt auf 1,3 R; ihre Bewegung je Trade kann größer sein. Die Zahl
   ist eine Größenordnung für die Zeitebene, keine exakte Obergrenze für Strategy01.
4. Für Tests: „Kanarienvogel muss traumhaft aussehen“ darf auf BTC 1m nicht netto geprüft
   werden (Audit-Fund F4).

**Offene Fragen** (Ideen, keine Entscheidungen):
- Kostenniveau: Wie sähe es mit Futures-Gebühren (Größenordnung 0,02–0,05 %) oder
  Maker-Ausführung aus? Als Sensitivität über `Settings(fee_rate=…)`, nicht als Wunschannahme.
- Zeitebene: Braucht Strategy01 größere Bewegungen je Trade (weitere Stops/Ziele, längere
  Haltedauer), damit die Gebühr in R klein wird? (Baseline: enge Stops sind netto am teuersten.)
- Lohnt Schritt 8 auf Strategy01 überhaupt, bevor die Kostenfrage geklärt ist — oder dient
  er vorerst nur der Pipeline (mit AAPL/MeanReg als Probe)?

## 2026-11-16 — AAPL-Holdout 2026-08 bis 2026-10 ist kontaminiert

Code-Stand: Modul A (Audit, Fund F1).  |  Daten: AAPL 1h (Yahoo).  |  Kein neuer Lauf.

**Festgestellt:** Holdout 2026-08 bis 2026-10 ist kontaminiert (K aus dem ganzen Jahr
gewählt, beide Läufe über 12 Monate). Genauer: `main_mean_reg.py` lief mit MeanRegControl
und MeanRegExtreme über 2025-11 bis 2026-10, und `K = 1.5` wurde aus der Verteilung der
Tagesrenditen des GANZEN Jahres festgelegt.

**Erkenntnis:** Diese drei Monate taugen nicht mehr als unberührter Holdout für `k`. Jede
Kennzahl darauf ist in-sample, egal wie der Optimierer später schneidet.

**Neu geladen, UNGESEHEN:** AAPL 1h 2024-11-18 bis 2025-10-31, 1.661 Bars, 239 Handelstage
(`raw/AAPL-yahoo-1h-2024-11-18_2025-11-01.csv`, sha256 54eb7185…b49849; processed/ 2024-11
bis 2025-10). Start erst am 18.11.: Yahoo liefert 1h-Bars nur 730 Tage zurück → 2024-11 ist
ein Teilmonat (9 Handelstage). Geprüft wurde NUR die Integrität: Zeilen roh = processed, keine
NaN, Zeit streng aufsteigend, keine Überschneidung mit 2025-11, OHLC konsistent, `Adj Close
== Close`, kein Split, 3 Dividenden, Bar-Starts 09:30–15:30 NY, 236 Tage × 7 Bars + 3
planmäßige halbe Tage × 3 Bars (2024-11-29, 2024-12-24, 2025-07-03), 11 fehlende Werktage =
Börsenfeiertage (inkl. 2025-01-09, Staatstrauer). Keine Preise, Kennzahlen, Verteilungen
oder Strategien darauf angesehen.

**Offene Fragen:**
- Werden die neuen 11½ Monate Holdout oder Research-Daten? (Julians Entscheidung.)
  Bis dahin: nicht laden, nicht plotten, nicht in Tests verwenden.

## 2026-10-18 — Baseline Strategy01, Jul+Aug 2026

Code-Stand: nach Schritt 7 (analytics).
Daten: BTCUSDT 2026-07 + 2026-08, 89.280 1m-Bars (01.07. 00:00 – 31.08. 23:59 UTC).
Kosten: Settings(initial_capital=100000.0, qty=1.0, tick_size=0.01, slippage_ticks=10, fee_rate=0.001).
Strategie: Strategy01(tick_size=0.01, reward_risk=1.3, trade_weekends=False).

**Gemessen** (aus strategy01_report.txt):

| Kennzahl | brutto | netto |
|---|---|---|
| Trades | 114 (Stop 60, Ziel 48, Zwangsschluss 6) | |
| Trefferquote | 44,74 % | 15,79 % |
| Break-even-Quote | 46,26 % | 68,74 % |
| Profit Factor | 0,94 | 0,09 |
| Schnitt R | +0,03 | −1,78 |
| Ergebnis USD | −408,73 | −15.639,72 (Gebühren 15.230,99) |

Konto: 100.000 → 84.360,28 (−15,64 %); Max-Drawdown −15.639,72 USD (−15,64 %) — das
Netto-Konto lag nie über dem Start. Sharpe −14,74 (62 Kalendertage, × √365).
Brutto-Konto: Hoch 100.229,58 am 25.08., Max-Drawdown brutto −1.643,49 USD.

Teilmengen (Profit Factor brutto / Schnitt R brutto): long 0,93 / +0,04, short 0,95 / +0,02,
Juli 0,73 / +0,13, August 1,17 / −0,06.

Stop-Weite (geteilt am Median 92,07 USD, je 57 Trades, aus dem Trade-Log im Speicher):

| | Ø Stop-Abstand | brutto USD | Ø R brutto | Gebühr in R (Median) | Ø R netto |
|---|---|---|---|---|---|
| enge Stops | 59,28 USD | +1.079,13 | +0,27 | 2,12 | −2,38 |
| weite Stops | 156,56 USD | −1.487,86 | −0,21 | 1,00 | −1,19 |

**Erkenntnis:**
1. Die Kosten sind das Problem, nicht die Richtung. Brutto liegt die Strategie knapp unter
   Break-even (44,7 % Treffer bei nötigen 46,3 %); die Gebühren (Ø 134 USD je Trade =
   0,2 % Hin+Rück) machen daraus −15,6 % in zwei Monaten. Gebühr in R: Median 1,45, max 10,5.
2. Enge Stops sind brutto besser (+0,27 R), netto aber am teuersten: die Gebühr hängt am
   Handelswert, das Risiko am Stop-Abstand → Gebühr in R = Gebühr / Risiko.
3. Ausführung plausibel: brutto häufen sich die R exakt bei −1 (Stop) und +1,3 (Ziel),
   kein Trade deutlich unter −1 R (keine weit übersprungenen Stops). Tages-Chart 02.07.
   passt zu den in 6f von Hand nachgerechneten Trades.
4. Juli und August verhalten sich verschieden (PF brutto 0,73 vs. 1,17). Zwei Monate sind
   zu wenig für belastbare Aussagen; der Sharpe ist nur eine grobe Größenordnung.

**Offene Fragen:**
- Kostenmodell: Was ergibt sich mit realistisch niedrigeren Gebühren (Maker-Orders fürs
  Ziel, Gebühren-Rabatte, Futures)? → `Settings(fee_rate=…)` als Sensitivität, nicht als
  Wunschannahme.
- Mindest-Stop-Abstand als Filter? Auf diesen Daten gefunden wäre er in-sample → nur mit
  Out-of-Sample-Test (Schritt 8).
- Mehr Monate laden, bevor optimiert wird.

### Vorgeschichte (Zwischenstände beim Bau, Details in CLAUDE.md)
- 2026-10-11, Schritt 6c — nur Zwangsschluss 16:29 (noch ohne Stop/Ziel): 43 Trades,
  brutto −1.770, Gebühren 5.723, netto −7.494 USD.
- 2026-10-11, Schritt 6e-2 — mit Stop/Ziel (Faktor 1,3): die 114 Trades dieser Baseline.
