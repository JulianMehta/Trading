# CLAUDE.md — Trading

Umgebung: Python 3.11, Conda-Env `trading` (Pakete darin per pip installiert), VS Code.
- Am Anfang jeder Session prüfen, ob `trading` aktiv ist; wenn nicht, aktivieren.
- VS Code: Interpreter muss auf `trading` stehen, sonst gelbe Import-Warnungen (Code läuft trotzdem).

Diese Datei enthält nur, was man NICHT aus dem Code lesen kann: Regeln, Entscheidungen mit
ihren Gründen, Stand der Arbeit, Fallen. Was Code, Docstrings oder Kommentare schon zeigen,
gehört nicht hierher. ERGEBNISSE gehören in research_log.md (in git, ein Eintrag pro
wichtigem Lauf), nicht in diese Datei.

## Wie du mit mir arbeitest (WICHTIGSTE REGEL)
- Ich bin Python-Anfänger (CS50-Niveau). Ich will JEDEN Teil verstehen.
- Erkläre das Konzept, BEVOR du Code schreibst.
- Kleine Schritte, eine Sache nach der anderen. Keine großen Code-Dumps.
- Kommentare erklären das WARUM, nicht das offensichtliche WAS.
- Wenn ich etwas nicht verstehe: anhalten, nicht auf Unverstandenem weiterbauen.
  (Ich habe schon einmal allen Code gelöscht, weil ich ihn nicht verstand.)

## Git
- Am Ende jeder Session committen, ohne extra nachzufragen.
- Nach jedem abgeschlossenen Schritt pushen. Hat eine Session viele wichtige Änderungen,
  auch früher pushen.

## Ziel
- Backtesting-Engine für Orderflow-Strategien. EIN Instrument, event-driven.
- Zweck: research-fundierte Orderflow-Hypothesen sauber testen (Richtung OFI/VPIN).
  Langfristig Richtung Live-Trading. Konkrete Strategien noch offen.
- Daten Phase 1: Krypto (Binance aggTrades, kostenlos, aggressor-getaggt).
  Phase 2+: Futures NQ/ES via Databento.

## Engine-Scope (fest)
- NUR Strategien, die zeilenweise (row-by-row) durch EINEN DataFrame laufen.
- Loop-Ebene = 1-MINUTEN-ZEIT-BARS, nicht Ticks (Entscheidung 2026-09-20).
  Grund: ein Monat BTCUSDT sind ~24 Mio. aggTrades → ein Python-Loop darüber dauert
  Minuten bis eine Viertelstunde pro Run. 1-min-Bars sind ~44.600 Zeilen → Sekunden.
  (Volumen-Bars wären für VPIN/OFI fachlich besser und bleiben eine spätere Option;
  Zeit-Bars bewusst gewählt, weil leichter nachvollziehbar.)
- KEIN Lookahead: Signal aus Bar i wird zum `open` von Bar i+1 + Slippage gefüllt.
  Von Anfang an so bauen, sonst wird es ein stiller Bug, der Ergebnisse schönrechnet.
- OUT OF SCOPE (spätere Fortsetzung, Strategy-Hedging): Pairs, Arbitrage, News-Trading.
  → engine/portfolio.py bleibt LEER (Multi-Positions-Logik; nicht befüllen).

## Code-Stil (Funktionen als Default)
- Default ist eine FUNKTION, nicht eine Klasse. Nicht alles in Klassen wickeln.
- Klasse NUR wenn BEIDES gilt: (1) hält Zustand, der sich über die Zeit ändert,
  UND (2) es gibt mehrere austauschbare Varianten. → Strategy (base ABC + konkret).
- Kleine Klasse ok für reinen Zustand: Position.
- `@dataclass` für reine Datenbündel ohne Verhalten: Order, Fill, Settings.
- Alles Zustandslose (laden, parsen, Features, Metriken) = Funktionen.

## Daten: drei Ebenen — "raw ist heilig"
1. raw/        Dateien exakt wie heruntergeladen (inkl. .CHECKSUM). UNVERÄNDERLICH: nie
               editieren, löschen oder entpacken (sonst zwei Formen derselben Daten).
               Einzige Quelle der Wahrheit; extern sichern.
2. processed/  Kanonische Parquets, strategie-UNABHÄNGIG. Auch die Bars liegen hier statt
               zur Laufzeit gebildet: neu rechnen kostete ~30 s pro Run, und 44.600 Bars
               kann man öffnen und anschauen, 24 Mio. Trades nicht. Das Trade-Parquet
               bleibt trotzdem (kanonische Ebene, später für VPIN/Tick).
3. Features    Zur LAUFZEIT im Speicher, strategie-spezifisch. NIE cachen (stale-cache-Bugs).
- Ein Getter PRO Anbieter (Binance, Yahoo; später Databento). Alle münden über den cleaner
  in EIN kanonisches Format.

## Daten-Stand (raw/ und processed/ liegen nicht in git)
- BTCUSDT 1m: 2026-07 + 2026-08, verifiziert (Zeilen roh = processed, Volumen Bars = Trades,
  buy + sell = volume, OHLC konsistent, keine Minute fehlt). Aug: echte Rally 18.–21.08.
  von ~64.700 auf ~78.300 — kein Datenfehler.
- AAPL 1h (Yahoo) 2025-11…2026-10: schon angesehen (Research-Daten). Der darin geplante
  Holdout 2026-08…10 ist kontaminiert (research_log.md).
- AAPL 1h 2024-11-18…2025-10-31: am 2026-11-16 geladen, nur Integrität geprüft, UNGESEHEN
  (kein Lauf, kein Plot). Holdout oder Research: offen → bis dahin nicht anfassen.

## Testen (was der Code nicht zeigt)
- Getestet heißt bisher: Unit-Tests + mindestens eine Mutation (Code absichtlich kaputt
  machen → Test muss rot werden) + Stichproben von Hand nachgerechnet.
- Preise/USD STRENG vergleichen (abs(a − b) < 1e-6), nicht np.isclose: dessen relative
  Toleranz (~0,60 USD bei 60.000) verschluckt einen Slippage-Fehler.
- close(i) == open(i+1) bei ~50 % der BTC-Bars → der Preis allein beweist keinen
  Lookahead-Schutz; an einer Bar mit close ≠ nächstem open oder über den Zeitstempel prüfen.
- Kausalität eines Features: Präfix-Test (Feature auf den ersten N Bars == erste N Werte
  des Features auf allen Bars).
- Von Hand Minute für Minute nachgerechnete Trades der CVD-Strategie (NY-Zeit), zum
  Abgleich: erster Stop 01.07. 12:22, erstes Ziel 02.07. 15:37, erster Zwangsschluss
  02.07. 16:20.

## CVD-Strategie
- VERBINDLICHE Spezifikation + Bau-Checkliste: strategy/CVD_spec.md — vor jeder Arbeit an
  der CVD-Strategie lesen, erledigte Punkte dort abhaken.
- Exhaustion (Preis ↑/↓, CVD nicht) ist eine spätere, eigene Strategie.
- Umbenannt 2026-11-21: Klasse Strategy01 → CVD, strategy_01.py → CVD.py,
  strategy_01_spec.md → CVD_spec.md, main.py → main_CVD.py. Ältere Commits,
  research_log.md (Einträge vor 2026-11-21) und archiv/step8-v1 nutzen die alten Namen.

## Stand der Arbeit (Haken = verstanden UND getestet)
0. [x] config/paths.py
1. [x] getter.py (Binance)
2. [x] cleaner.py: Trade-Parquet + 1-min-Bars
3. [x] loader.py + Engine-Grundgerüst
4. [x] processor.py: erstes Feature (CVD)
5. [x] base.py + CVD.py + Column-Contract (verstanden 2026-09-26)
6. [x] orders, execution, position inkl. Stop/Ziel und R im Trade-Log (verstanden 2026-10-11)
7. [x] analytics: Kennzahlen, Bericht, Grafiken; research_log.md angelegt (verstanden 2026-10-18)
8. [ ] Optimierung: erst Out-of-Sample (train/test), später Walk-forward
       — NEUSTART 2026-11-21 (Monte-Carlo + Optimierung von vorne, in kleinen Schritten).
         Der erste Anlauf (Spec.md, AUDIT.md, tests/, leere monte_carlo/-Dateien) ist
         gelöscht und im Branch archiv/step8-v1 gesichert — nur zum Nachschlagen, NICHT
         darauf aufbauen. Gearbeitet wird weiter auf feature/step8-optimization.
       Was aus dem ersten Anlauf als WISSEN bleibt: research_log.md, Einträge 2026-11-16
       (Lookahead-Audit: kein Lookahead, Funde F1–F9; F2 und F3 betreffen den Optimierer).
9. [ ] monte_carlo/ — Monte-Carlo-Simulationen (noch nichts gebaut)
       [ ] 9a bootstrap
       [ ] 9b block_bootstrap
       [ ] 9c gbm
       [ ] 9d reshuffle
10. [ ] GitHub-Veröffentlichung vorbereiten, damit auch andere die Engine nutzen können
       — v0.1 veröffentlicht 2026-12-21 (Tag v0.1.0: README englisch, MIT-Lizenz,
         requirements.txt/environment.yml). Vorgezogen vor 8/9. Entscheidung 2026-12-21:
         erst eine benutzbare Version, Rest später (Liste unten). Haken erst, wenn die Liste
         abgearbeitet ist.

Mit Schritt 10 ist das Projekt erstmal fertig (bis Januar 2027).
Doku erst, wenn alles komplett fertig ist. Ein Gerüst steht schon im Claude Doc
"Trading-Engine — Code & Datenfluss" (noch kein Kapitel geschrieben):
https://claude.ai/code/artifact/8bdbadd3-3f41-41a9-8a5c-13f68310efa8
Ausnahme: README.md (v0.1). Wer Bedienung, Datenformat oder Strategie-Vertrag ändert,
pflegt die README mit — sie ist das Erste, was Fremde lesen.

## Offen nach v0.1 (Review 2026-12-21)
Bewusst NICHT in v0.1. Stehen als "Known limitations" in der README — beim Erledigen dort
mit austragen.
- Tests + CI (GitHub Actions, auf kleinen künstlichen Bars → ohne Download).
- Binance vor 2025: Zeitstempel in MILLIsekunden (ab 2025 Mikrosekunden). v0.1 weist sie
  laut ab (getter + cleaner) → später umrechnen statt abweisen.
- LONG→SHORT direkt: make_order erzeugt Menge 2, Position.apply_fill wirft ValueError.
  Unterstützen (schliessen + eröffnen) oder im Vertrag (base.py) verbieten.
- F2 / F3 aus research_log.md (Gap über den Stop beim Einstieg; offene Position am Datenende).
- resample_5m bricht bei fehlenden Minuten ab (illiquide Paare).
- Equity nur bei Trade-Ende → Drawdown in offenen Trades unsichtbar (mark-to-market fehlt).
- Kommandozeilen-Argumente statt SYMBOL/MONTHS fest in getter, cleaner, main-Dateien.
- Kleine Demo über Binance-TAGESdateien (statt 720 MB Download zum Ausprobieren).
- format_table von main_CVD nach analytics/ (main_mean_reg importiert sie aus main_CVD).
- "BTC" in Engine-Kommentaren verallgemeinern; leeres portfolio.py erklären; Namen
  mean_reg (→ mean_rev?) und data/ (enthält Code, nicht Daten) überdenken.
- Yahoo gibt 1h-Bars nur ~730 Tage zurück → AAPL-Beispiel nur bis ~Ende 2027 nachladbar.
- Code-Kommentare und Ausgaben auf Englisch? (offen)
