# research_log.md — Forschungs-Logbuch

Dauerhafte Stelle für ERGEBNISSE (in git). `results/` wird bei jedem Lauf überschrieben;
hierher kommt nur, was man später wiederfinden will.

Regeln:
- Ein Eintrag pro WICHTIGEM Lauf, von Hand. Neuester Eintrag oben.
- Zahlen aus `results/strategy01_report.txt` übernehmen (nicht nachrechnen, nicht runden
  „nach Gefühl“). Konfiguration immer mit angeben — eine Zahl ohne Konfiguration ist wertlos.
- Trennen: **gemessen** (Zahlen) / **Erkenntnis** (was die Zahlen bedeuten) / **offene Fragen**.
- Ideen sind keine Entscheidungen: jede Parameter-Änderung, die AUF DIESEN Daten gefunden
  wird, ist in-sample → erst mit Out-of-Sample-Test (Schritt 8) glauben.

Vorlage:
```
## JJJJ-MM-TT — Titel
Code-Stand: …  |  Daten: …  |  Kosten: Settings(…)  |  Strategie: Strategy01(…)
Gemessen: …
Erkenntnis: …
Offene Fragen: …
```

---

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
