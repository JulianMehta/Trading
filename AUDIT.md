# AUDIT.md — Lookahead- und Leakage-Audit (Spec Modul A)

Stand: 2026-11-16. Geprüft wurde der Code auf `main` (Commit 95c75a7), ohne ihn zu ändern.
Alle Zahlen unten stammen aus Läufen auf den echten Daten (BTCUSDT 1m Jul+Aug 2026,
AAPL 1h 2025-11 bis 2026-10). Die Prüf-Skripte liegen noch im Scratchpad; als pytest-Tests
ins Repo (`tests/`) kommen sie Schritt für Schritt — siehe „Noch offen" ganz unten.

## Kurzfassung

**Kein Lookahead gefunden.** Alle Features bestehen den Präfix-Test, die Engine füllt nie in
der Signal-Bar, die Yahoo-Daten sind unangepasst und tragen den Bar-Start als Zeitstempel.

Es gibt aber neun Funde. F1–F4 brauchen vor Modul B eine Entscheidung, F5–F9 sind zur Kenntnis:

| Nr. | Fund | Risiko |
|---|---|---|
| F1 | Der geplante AAPL-Holdout (2026-08 bis 2026-10) wurde schon angesehen | **hoch** (für die Aussagekraft, nicht für den Code) |
| F2 | Einstiegs-Bar öffnet jenseits des Stops → Backtest bricht mit `ValueError` ab | mittel |
| F3 | Am Datenende offene Position fehlt im Trade-Log und im Kontostand | mittel |
| F4 | Kanarienvogel auf BTC 1m verliert NETTO trotz perfektem Blick in die Zukunft | mittel (Test-Falle) |
| F5 | `add_bars_left` zählt Zeilen statt Kalender — in den heutigen Daten folgenlos | niedrig |
| F6 | Sehr kleiner Stop-Abstand bläht R-Werte auf | niedrig |
| F7 | Yahoo: 8 Bars mit Volumen 0, halbe Tage ohne letzte halbe Stunde | niedrig |
| F8 | Ziel bei Gap wird zum Ziel gefüllt, nicht zum besseren open | niedrig (konservativ) |
| F9 | Auswahl-Bias: AAPL und die zwei BTC-Monate sind rückblickend gewählt | nur benannt |

---

## 1. Präfix-Test aller Features — bestanden

**Idee:** Ein Feature ist kausal, wenn sein Wert in Bar i sich nicht ändert, sobald man die
Zukunft abschneidet. Also: Feature auf den ersten N Bars berechnen und mit den ersten N Werten
des Features auf allen Bars vergleichen. Streng (kein `isclose`), NaN gilt als gleich NaN.

| Geprüft | Schnitte N | Ergebnis |
|---|---|---|
| BTC, ganze Kette `main.build_features` (32 Spalten: `add_cvd_wicks`, `add_ny_time`, `add_swings`, `add_prev_close`, `add_5m_so_far`, `resample_5m`, `add_trend`, `attach_5m`) | 83: Ränder (1–11, Tagesgrenze ±5, Monatsgrenze ±3, Datenende −1…−4) + 60 zufällige, also auch mitten in Tag und 5m-Kerze | alle Spalten gleich |
| BTC, 5m-DataFrame für sich (`resample_5m` → `add_swings` → `add_trend`) | dieselben 83 | alle Spalten gleich; unfertige letzte Kerze wird korrekt weggelassen (N // 5 Kerzen) |
| AAPL, ganze Kette `main_mean_reg.build_features` (`add_ny_time`, `add_day_open`, `add_bars_left`, `add_day_log_return`, `add_day_vol`) | **jeder** Schnitt 1…1742 | alle Spalten gleich, außer `bars_left` (→ F5) |
| Kanarienvogel-Spalte `next_close = close.shift(-1)` | jeder Schnitt | weicht bei 1741 von 1742 Schnitten ab → **der Test erkennt Lookahead** |

`bars_left` fällt wie erwartet durch: bei 1492 Schnitten, und zwar bei genau allen Schnitten
mitten im Tag. Bei allen 250 Schnitten an einem Tagesende ist es gleich. Das ist die
dokumentierte Ausnahme, kein neuer Fund — der Test im Repo muss sie ausdrücklich als Ausnahme
führen (Schnitte nur an Tagesgrenzen), statt sie stillschweigend auszulassen.

## 2. `attach_5m` / `known_at` — korrekt

Gemessen über alle 89.280 Minuten: Abstand zwischen 1m-Zeitstempel und Start der sichtbaren
5m-Kerze, je nach Minute innerhalb der Kerze:

| Minute in der 5m-Kerze | 0 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| sichtbare Kerze begann vor | 5 min | 6 min | 7 min | 8 min | **4 min** |

Minuten 0–3 sehen die VORIGE Kerze, erst Minute 4 (die letzte, mit deren Schluss die Kerze
fertig ist) sieht die eigene. Die ersten vier Bars des Datensatzes sehen nichts (NaT).
Tagesgrenze: Die Bar 00:00 UTC sieht die Kerze 23:55 des Vortags, der CVD startet bei 0 — beides richtig.

## 3. Engine-Ränder (künstliche Bars, Skript-Strategie)

| Fall | Verhalten | Urteil |
|---|---|---|
| Stop und Ziel in derselben Bar | Stop gewinnt (−1,09 R inkl. Slippage) | korrekt, konservativ |
| Stop und Ziel schon in der Einstiegs-Bar | Stop gewinnt, Ein- und Ausstieg in derselben Bar | korrekt |
| Gap unter den Stop bei offener Position | Fill zum open − Slippage (−4,7 R statt −1 R) | korrekt, realistisch |
| Gap über das Ziel | Fill genau zum Ziel | → F8 |
| Einstiegs-Bar öffnet jenseits des Stops | `ValueError`, Lauf bricht ab | → F2 |
| Einstiegs-Bar öffnet knapp vor dem Stop | Trade mit winzigem Risiko | → F6 |
| Signal in der letzten Bar | bleibt ungefüllt | korrekt |
| Position am Datenende offen | kein Trade, Kontostand unverändert | → F3 |

## 4. Yahoo-Daten (AAPL 1h) — in Ordnung

- **Zeitstempel = Bar-START:** erste Bar jedes Tages 09:30 NY, letzte 15:30. Die 09:30-Bar hat
  das höchste Volumen (Median 8,0 Mio., Eröffnung), die 15:30-Bar ist nur 30 min lang.
- **Keine rückwirkende Anpassung:** `auto_adjust=False`; in der raw-CSV ist `Adj Close == Close`
  in allen 1742 Zeilen. 4 Dividenden (0,26–0,27 USD), kein Split im Zeitraum.
  Einschränkung: Splits rechnet Yahoo IMMER zurück, auch mit `auto_adjust=False`. Hier gab es
  keinen; bei anderen Aktien oder längeren Zeiträumen wären alte Preise dann nicht die gehandelten.
- **Handelstage:** 250, davon 248 mit 7 Bars. Die 10 fehlenden Werktage sind US-Feiertage.
- OHLC in allen Bars konsistent. Größter Übernacht-Sprung: 9,1 % am 2026-07-31 — ob das echt
  ist (Quartalszahlen?), konnte ich nicht gegenprüfen. Die Strategien halten nie über Nacht,
  der Sprung landet also in keinem Trade.

## 5. Kontroll-Strategien

**Zufallsstrategie** (zufällige Richtung, feste Haltedauer, viele Seeds):

| Daten | Kosten | Trades | Brutto-Schnitt/Trade | erwartet (−Slippage) | t-Wert der Abweichung |
|---|---|---|---|---|---|
| BTC 1m, 100 Seeds | keine | 81.427 | −0,39 USD | 0,00 | −1,07 |
| BTC 1m, 100 Seeds | Standard | 81.427 | −0,59 USD | −0,20 | −1,07 |
| AAPL 1h, 300 Seeds | keine | 40.133 | −1,67 USD | 0,00 | −1,06 |
| AAPL 1h, 300 Seeds | AAPL | 40.133 | −5,67 USD | −4,00 | −1,06 |

Brutto ≈ 0 ist erfüllt (|t| ≈ 1, also im Rauschen). Netto = Brutto − Gebühren, exakt. Wichtig
für den späteren Test: `gross_pnl` enthält die Slippage (sie steckt im Fill-Preis). „Brutto ≈ 0"
gilt also nur mit `slippage_ticks=0`; sonst ist der Erwartungswert −2 × Slippage × Menge.
Einzelne Seeds streuen stark (AAPL ohne Kosten: bester +12.131, schlechtester −11.278 USD) —
genau das Material für die Overfitting-Demo in Modul B.

**Kanarienvogel** (liest `next_close`):

| Daten | Trades | Trefferquote netto | brutto | netto |
|---|---|---|---|---|
| AAPL 1h | 597 | 89,1 % | +104.032 | +102.695 (t = 15,2) |
| BTC 1m | 29.444 | 5,0 % | +1.199.597 | −2.717.752 |

---

## Funde im Einzelnen

### F1 — Der AAPL-Holdout ist nicht mehr unberührt (Risiko hoch)
- **Fundstelle:** `main_mean_reg.py` (`MONTHS`, `K = 1.5`), Spec E3.
- **Beleg:** Beide MeanReg-Läufe (t-Wert 0,20 und −1,44) liefen über alle 12 Monate, also
  auch über 2026-08 bis 2026-10. `K = 1.5` wurde „aus der Verteilung" festgelegt — und
  `plot_day_returns` zeigt die Verteilung des GANZEN Jahres. Ein Holdout ist nur etwas wert,
  wenn vorher weder Ergebnisse noch Parameter-Entscheidungen von ihm abhingen.
- **Vorschlag:** Das ist kein Code-Fehler und heute unschädlich (Ziel ist die Pipeline-Probe).
  Aber ehrlich festhalten: der Holdout 2026-08…10 ist für `k = 1,5` verbraucht. Ein echter
  Holdout sind erst Daten, die nach heute dazukommen (ab 2026-11) oder ein anderes Symbol.
- **Stand 2026-11-16:** Im `research_log.md` festgehalten. Zusätzlich AAPL 1h 2024-11-18 bis
  2025-10-31 nachgeladen (1.661 Bars), nur auf Integrität geprüft, sonst UNGESEHEN. Ob Holdout
  oder Research-Daten: Entscheidung offen (Spec E3).

### F2 — Einstiegs-Bar öffnet jenseits des Stops → Abbruch (Risiko mittel)
- **Fundstelle:** `engine/position.py:80` (`_open`), ausgelöst über `engine/engine.py:48`.
- **Beleg:** Long-Signal mit Stop 99, nächste Bar öffnet bei 98 → `ValueError: Stop 99.0 liegt
  nicht auf der Verlustseite des Einstiegs 98.1`. Die Strategie prüft den Stop gegen den
  Schlusskurs der Signal-Bar, gefüllt wird aber erst zum nächsten open.
- **Einordnung:** Kein Lookahead und laut statt still — gut. In Jul+Aug kam es nicht vor
  (kleinster Abstand Fill–Stop: 12,30 USD). In Modul B aber laufen viele Parameter über mehr
  Daten; ein einziger solcher Gap bricht dann eine ganze Suche ab.
- **Vorschlag (deine Entscheidung):** Order in diesem Fall nicht ausführen (wie eine von der
  Börse abgelehnte Order) und zählen. Bis dahin: Abbruch stehen lassen.

### F3 — Offene Position am Datenende verschwindet (Risiko mittel)
- **Fundstelle:** `engine/engine.py:70-73`.
- **Beleg:** Position in der letzten Bar offen, Preis +20 → 0 Trades, Kontostand 100.000.
- **Einordnung:** Für die heutigen Strategien folgenlos (beide Datensätze enden flat). Bei
  Walk-Forward wird aber an vielen Stellen geschnitten.
- **Vorschlag:** Wie in der Spec (4.2): `run_trial` prüft `position.qty != 0` → `ValueError`.
  Die Engine selbst bleibt unverändert.
- **Dazu passend, für Modul B:** `MeanRegControl` entscheidet in der letzten Bar von Tag d für
  Tag d+1. Ein frisches Strategie-Objekt am Anfang eines Test-Fensters kennt diese Entscheidung
  nicht → am ersten Tag jedes Fensters fehlt ein Trade. Akzeptanztest 4.6.1 (OOS-Trades ==
  normaler Lauf) scheitert sonst genau daran. Lösung dort besprechen (z. B. Lauf einen Tag
  früher starten und nur Trades im Fenster zählen).

### F4 — Kanarienvogel verliert auf BTC 1m netto (Test-Falle, Risiko mittel)
- **Beleg:** Tabelle oben. Perfektes Wissen über die nächste Minute bringt brutto +1,2 Mio.,
  netto −2,7 Mio. USD: die Gebühr (Ø 133 USD je Trade, 0,2 % hin und zurück) ist größer als
  die typische 1-Minuten-Bewegung.
- **Folge:** Ein Test „Kanarienvogel muss traumhaft aussehen" darf auf BTC 1m nicht netto
  prüfen — er wäre rot, obwohl der Lookahead da ist. Kanarien-Tests auf AAPL oder brutto.
- **Nebenbei die härteste Zahl zu Strategy01:** Auf 1m-BTC-Spot mit 0,10 % Taker-Gebühr
  reicht nicht einmal Hellsehen über eine Minute. Bestätigt Punkt 2 der Spec.

### F5 — `add_bars_left` zählt Zeilen (Risiko niedrig)
- **Fundstelle:** `data/processor.py:85-96`.
- **Beleg:** Nur 2 von 250 Tagen haben nicht 7 Bars: 2025-11-28 und 2025-12-24, je 3 Bars
  (09:30, 10:30, 11:30). Beides sind planmäßige halbe Börsentage — vorher bekannt, also durch
  die Begründung im Code gedeckt. Kein Tag mit einer zufällig fehlenden Bar.
  Betroffen: 2 Trades der Kontrolle (Ausstieg 11:30), 0 Trades von MeanRegExtreme.
- **Einordnung:** In diesen Daten kein Lookahead. Die Annahme ist aber nirgends geprüft: fehlt
  künftig mitten im Tag eine Bar, verschiebt sich der Ausstieg still.
- **Vorschlag:** Test im Repo, der genau das festhält: jeder Tag hat 7 Bars, Ausnahmen nur
  aus einer festen Liste bekannter halber Tage. Neue Daten mit Lücke → Test rot.

### F6 — Winziger Stop-Abstand bläht R auf (Risiko niedrig)
- **Beleg:** Öffnet die Einstiegs-Bar knapp vor dem Stop, ist das Risiko fast 0; im Kunstfall
  0,15 USD → „+2 R" sind 0,30 USD. Echt: 1 Trade mit Risiko < 20 USD (bekannt aus 6e-3:
  Gebühren bis 10,5 R).
- **Einordnung:** USD-Zahlen stimmen. Nur Schnitte in R werden von solchen Trades dominiert.
- **Vorschlag:** Optimierer-Zielgröße in USD/Sharpe (wie E4), nicht in R.

### F7 — Yahoo-Datenqualität (Risiko niedrig)
- 8 Bars mit `volume == 0` bei normal bewegten Preisen (z. B. 2025-12-03 15:30) → Yahoo-Lücke
  im Volumen. Die MeanReg-Strategien lesen kein Volumen. Für volumenbasierte Strategien wären
  die Yahoo-Bars ungeeignet.
- Halbe Tage: letzte Bar 11:30–12:30, die halbe Stunde bis 13:00 fehlt. Die „Tageskerze"
  dieser 2 Tage endet 30 min zu früh (im Code dokumentiert). Unschärfe, kein Lookahead.
- Nicht geprüft: ob das `close` der 15:30-Bar der offizielle Schlusskurs (Auktion) ist.
  Entschieden wird nach Börsenschluss für den nächsten Morgen — zeitlich in jedem Fall sauber.

### F8 — Ziel bei Gap (Risiko niedrig, konservativ)
- **Fundstelle:** `engine/execution.py:70-72`. Bar öffnet bei 105 über dem Ziel 102,30 → Fill
  102,30. Real bekäme die Limit-Order den besseren open. Rechnet zu unseren Ungunsten → lassen.

### F9 — Auswahl-Bias (nur benannt)
- AAPL wurde rückblickend gewählt (bekannter, liquider Gewinner), ein einziges Symbol, 12 Monate.
- BTC: 2 Monate, darin die Rally 18.–21.08. (+21 %). Zwei Monate sind ein Marktregime, kein Test.
- Jede Strategie-Idee, die nach Ansicht dieser Daten entstand, ist auf ihnen in-sample.

---

## Vormerkungen für Modul B, Schritt 4.2 (`run_trial`)
Drei Dinge aus diesem Audit, die beim Bau von 4.2 auf den Tisch müssen. Hier nur notiert,
noch nichts entschieden oder geändert.
1. **F2 muss VOR dem Optimierer gefixt sein.** Öffnet eine Einstiegs-Bar jenseits des Stops,
   bricht die Engine mit `ValueError` ab. In einem Einzellauf ist das gut (laut statt still),
   in einer Parameter-Suche stürzt damit ein ganzes Grid mittendrin ab. Der Fix ändert
   Bestandscode (`engine/position.py` oder `engine/engine.py`) → braucht Julians OK.
   `tests/test_engine_edges.py::test_einstiegs_bar_oeffnet_unter_dem_stop_bricht_ab` ändert
   sich dann bewusst mit.
2. **F3:** `run_trial` prüft nach dem Lauf `position.qty != 0` → `ValueError`. Engine bleibt.
3. **Lücke am ersten Test-Tag (MeanRegControl):** Die Strategie entscheidet am Vorabend. Ein
   frisches Objekt am Fensteranfang handelt am ersten Tag nicht → je Fenster fehlt ein Trade,
   und Akzeptanztest 4.6.1 (OOS-Trades == normaler Lauf) scheitert. Lösung in 4.2 besprechen.

## Nicht geprüft
- Cleaner Binance (Trades → Bars): laut `CLAUDE.md` bereits verifiziert, hier nicht wiederholt.
- `analytics/` (Kennzahlen): nicht Teil eines Lookahead-Audits.
- Sommerzeit-Umstellung in Strategy01: liegt nicht im Datenzeitraum Jul+Aug.

## Tests im Repo (nachgezogen 2026-11-16)
`python -m pytest tests -v` → 30 Tests grün, ~60 s.
- `tests/test_prefix.py` — Präfix-Test je Feature-Funktion, `bars_left` als erklärte Ausnahme,
  Kalender-Test (F5), Kanarien-Spalte wird gemeldet.
- `tests/test_control_strategies.py` — Zufall brutto ≈ 0, Kosten Trade für Trade exakt, Kanarienvogel.
- `tests/test_engine_edges.py` — die Tabelle aus Abschnitt 3.

**Mutationen** (auf einer Kopie des Repos, 12 Stück): 10 sofort rot. Zwei überlebten zuerst
und haben die Tests verbessert:
- „Slippage zu unseren Gunsten" überlebte den Vergleich der Schnitte (Rauschen ~2 USD je Trade
  verdeckt 4 USD Slippage) → Test vergleicht jetzt Trade für Trade streng → rot.
- Ein seltener Lookahead in `add_swings` (Hoch inkl. späterer Dojis; ändert 4 von 20.443
  Swing-Highs) überlebte die 60 Stichproben-Schnitte → neuer Test mit JEDEM Schnitt der ersten
  drei Tage → rot.

**Grenze des Präfix-Tests (ehrlich):** Er beweist Kausalität nur für die geprüften Schnitte.
BTC: jeder Schnitt der ersten 3 Tage + 60 Stichproben über 2 Monate. Ein Lookahead, der
seltener als etwa einmal in drei Tagen einen Wert ändert, kann durchrutschen. AAPL: jeder
Schnitt, dort gibt es diese Lücke nicht. Außerdem prüft er nur OB ein Feature in die Zukunft
schaut, nicht ob es fachlich RICHTIG ist (eine Mutation, die alle Swings löscht, bleibt grün).
