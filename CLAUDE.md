# CLAUDE.md — Trading

Umgebung: Python 3.11, Conda-Env `trading` (immer zuerst `conda activate trading`), VS Code.
Libs: pandas, requests, pyarrow, python-dotenv, matplotlib.

## Wie du mit mir arbeitest (WICHTIGSTE REGEL)
- Ich bin Python-Anfänger (CS50-Niveau). Ich will JEDEN Teil verstehen.
- Erkläre das Konzept, BEVOR du Code schreibst.
- Kleine Schritte, eine Sache nach der anderen. Keine großen Code-Dumps.
- Kommentare erklären das WARUM, nicht das offensichtliche WAS.
- Wenn ich etwas nicht verstehe: anhalten, nicht auf Unverstandenem weiterbauen.
  (Ich habe schon einmal allen Code gelöscht, weil ich ihn nicht verstand.)

## Ziel
- Backtesting-Engine für Orderflow-Strategien. EIN Instrument, event-driven.
- Zweck: research-fundierte Orderflow-Hypothesen sauber testen (Richtung OFI/VPIN).
  Langfristig Richtung Live-Trading. Konkrete Strategien noch offen.
- Daten Phase 1: Krypto (Binance aggTrades, kostenlos, aggressor-getaggt).
  Phase 2+: Futures NQ/ES via Databento.

## Engine-Scope (fest)
- NUR Strategien, die zeilenweise (row-by-row) durch EINEN DataFrame laufen.
- Column-Contract Pattern: jede Strategie deklariert `required_columns`; die Engine
  validiert den DataFrame VOR dem Run. Dadurch ist der Engine egal, woher eine Spalte
  kommt (Orderflow, Indikator, ML) — das macht sie über Strategien wiederverwendbar.
- Strikte Trennung: Signal (Strategie) ↔ Order ↔ Fill/Execution ↔ Position.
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
- Am Anfang jeder session, überprüfe ob das Conda enviroment "trading" aktiviert ist, wenn nicht, aktiviere es.

## Daten-Pipeline: drei Ebenen — "raw ist heilig"
1. raw/       ZIPs exakt wie heruntergeladen. UNVERÄNDERLICH, nie editieren/löschen.
                   Einzige Quelle der Wahrheit; extern sichern.
2. processed/ Geparste, getypte, kanonische Parquet-Dateien. Strategie-UNABHÄNGIG.
                   Einmal pro Symbol erzeugt und gespeichert.
3. Features (CVD…) Zur LAUFZEIT im Speicher berechnet. Strategie-spezifisch.
                   NICHT cachen → verhindert stale-cache-Bugs beim Weiterentwickeln.

Trade-Parquet (kanonisch, anbieter-neutral): processed/BTCUSDT-2026-08_trades.parquet
  timestamp (UTC, µs), price (float64), qty (float64), buyer_is_aggressor (bool), n_trades (int64)
- buyer_is_aggressor = NOT isBuyerMaker. Die verdrehte Binance-Logik wird im cleaner EINMAL
  umgedreht; ab hier gilt überall: True = Käufer hat aggressiv gekauft.
- n_trades = lastId - firstId + 1 (echte Trades hinter einem aggTrade).
- Nicht sortiert, sondern GEPRÜFT (Zeit darf nie rückwärts laufen) — stückweise kann man
  nicht sortieren; Binance liefert bereits geordnet. Abweichung → laut abbrechen.

Wo liegen die BARS? → in processed/, als ZWEITE Datei neben dem Trade-Parquet.
- Begründung: Bar-Bildung ist deterministische, strategie-UNABHÄNGIGE Aggregation —
  kein Feature. Sie bei jedem Run über 24 Mio. Zeilen neu zu rechnen kostet ~30 s/Run.
  Nebeneffekt, der hier zählt: 44.600 Bars kann man öffnen und anschauen, 24 Mio. nicht.
- Das Trade-Level-Parquet bleibt TROTZDEM erhalten (kanonische Ebene, später für VPIN/Tick).
- Bar-Größe gehört in den DATEINAMEN (BTCUSDT-2026-08_1min.parquet), damit nie zwei
  Auflösungen stillschweigend vermischt werden.
- Bar-Schema hält nur Rohaggregate, KEINE Features:
  timestamp (Bar-Start, UTC), open, high, low, close, volume, buy_volume, sell_volume, trades,
  delta_high, delta_low
  → delta_high/low = max/min des laufenden Deltas INNERHALB der Minute (Start 0 zählt mit,
    also delta_high ≥ 0 ≥ delta_low) = exakte CVD-Wicks. Nur aus Trades berechenbar,
    deshalb im cleaner (Rohaggregat, Ebene 2). In ~97 % der Minuten > Endstand.
  → buy_volume = Volumen, bei dem der KÄUFER Aggressor war (buyer_is_aggressor == True).
  → trades = Summe n_trades = ECHTE Trades, nicht Anzahl aggTrades (anbieter-unabhängig).
  → Bars werden aus dem fertigen Trade-Parquet gebildet (zurücklesen, ~1 GB RAM), nicht pro
    Chunk — sonst würden Minuten an Chunk-Grenzen zerschnitten.
  → delta = buy_volume - sell_volume und cvd = delta.cumsum() bleiben LAUFZEIT (Ebene 3).
- Minuten ohne Trades werden weggelassen (bei BTCUSDT kommen keine vor).

## Daten-Details: Binance aggTrades (Fallstricke!)
- Quelle: data.binance.vision, monatliche ZIPs (NICHT die REST-API fürs Backfill).
  URL: /data/spot/monthly/aggTrades/<SYMBOL>/<SYMBOL>-aggTrades-<YYYY>-<MM>.zip
- Jede ZIP hat eine `.CHECKSUM` (SHA256) daneben.
- CSV hat KEINEN Header → `header=None`, Spalten selbst benennen:
  aggTradeId, price, qty, firstId, lastId, timestamp, isBuyerMaker, isBestMatch
- timestamp ist MIKROSEKUNDEN (seit 2025) → beim Parsen `unit="us"`, sonst falsches Datum.
- isBuyerMaker=True → der VERKÄUFER war der Aggressor (wichtig fürs CVD-Vorzeichen).
- aggTrades fasst Trades gleicher Preis/Seite/Zeit zusammen (firstId..lastId).
- GRÖSSENORDNUNG (gemessen an BTCUSDT 2026-08): 2,07 GB CSV ≈ 24 Mio. Zeilen pro Monat.
  → beim Parsen NICHT am Stück laden: `usecols` (nur price, qty, timestamp, isBuyerMaker)
    + `chunksize`, und das Parquet über `pyarrow.ParquetWriter` stückweise schreiben.

## Download-Integrität — "nichts geht verloren"
- Ein Getter PRO Provider (getter.py = Binance; später databento). Alle münden über
  cleaner.py in EIN kanonisches Format.
- Vier Eigenschaften im Download:
  1. Checksum prüfen: SHA256 der ZIP gegen die `.CHECKSUM`.
  2. Atomic write: erst in `.part` laden, erst nach bestandener Prüfung final umbenennen.
  3. Idempotent: existiert & gültig → überspringen (Skript jederzeit neustartbar).
  4. Manifest: manifest.csv (im Projekt-Root) mitschreiben (symbol, month, sha256, size_bytes,
     downloaded_at, rows). Getter lässt `rows` leer; der cleaner trägt die Zeilenzahl nach
     (er zählt beim Parsen ohnehin). Eine Zeile pro Monat.
- .CHECKSUM bleibt dauerhaft neben der ZIP in raw/ (Idempotenz-Prüfung läuft offline dagegen).
- Getter-Aufruf: `python -m data_getter.getter` (Symbol + Monate als Konstanten unten im File).

## Datei-Landkarte (Ziel — wächst mit; NICHT alle Files sofort füllen)
- main_CVD.py                 Einstieg: verdrahtet config + Daten + Strategie + Engine + analytics.
- config/paths.py             Pfad-Konstanten (raw/, processed/, manifest.csv) + processed_path()
                              (Parquet-Dateinamen; cleaner schreibt, loader liest → EINE Stelle).
- config/settings.py          Startgeld, Slippage, Instrument-Defs. Konstanten / dataclass.
- data_getter/getter.py       Download der raw-ZIPs + Integrität (s.o.).
- data_getter/cleaner.py      raw-ZIP → kanonisches processed-Parquet (parsen, Header, sortieren).
- data/loader.py              Parquet → DataFrame. Stumpfes I/O, kein Feature-Kram.
                              load_bars(symbol, [(Jahr, Monat), …]); timestamp bleibt normale
                              Spalte. load_trades erst, wenn gebraucht (VPIN/Tick).
- data/processor.py           Feature-Berechnung zur Laufzeit (add_cvd() …). Strategie-spezifisch.
- strategy/base.py            Abstrakte Basisklasse (ABC): generate_signal() + required_columns.
- strategy/CVD.py             Erste konkrete Strategie (Klasse CVD), erfüllt den base-Vertrag.
- engine/engine.py            row-by-row Loop; validiert Column-Contract; treibt den Fluss unten.
- engine/orders.py            Signal → genormte Order (dataclass).
- engine/execution.py         Fill simulieren (Slippage, überhaupt füllbar?).
- engine/position.py          Die EINE offene Position + Trade-Log + Equity (Zustand).
- analytics/metrics.py        Kennzahlen als Funktionen auf dem Trade-Log (rechnet nur, speichert
                              nichts): trade_stats/stats_table, equity_curve, drawdown,
                              daily_pnl, sharpe, account_stats.
- analytics/visualisation.py  Grafiken als Funktionen → Figure (speichert nicht): plot_equity,
                              plot_r_histogram, plot_trade_day.
- raw/                        Enthält Rohe Daten von dem Daten-Anbieter
- processed/                  Enthält die verarbeiteten Roh-Daten
- results/                    Ausgaben eines Laufs: strategy01_report.txt (Konfiguration +
                              Kennzahlen, wortgleich zum Terminal), _trades.csv/_events.csv
                              (Zeiten auch in NY), _equity.png, _r.png, _day_<Datum>.png.
                              Per `python main_CVD.py` jederzeit neu erzeugbar → nicht in git.
- research_log.md             DAUERHAFTE Ergebnis-Doku (in git): pro wichtigem Lauf Datum,
                              Konfiguration, Kernzahlen, Erkenntnis, offene Fragen. Neue
                              Ergebnisse gehören DORT hin, nicht in diese Datei.

Fluss pro Bar: Strategie → SIGNAL → orders (Order) → execution (FILL, mit Slippage)
→ position/Konto aktualisieren → analytics.  (Signal = Absicht; Fill = was real geschah.)

## Build-Reihenfolge (Haken, wenn verstanden UND getestet)
0. [x] config/paths.py: Pfad-Konstanten, vom File aus verankert (ROOT = .parent.parent)
1. [x] getter.py: raw-ZIPs holen + verifizieren
2. [x] cleaner.py: raw-ZIP → processed-Trade-Parquet, daraus 1-min-Bar-Parquet
3. [x] loader.py + engine-Grundgerüst: Parquet laden, row-by-row Loop
4. [x] processor.py: erstes Feature (CVD)
5. [x] base.py + CVD.py + Column-Contract-Validierung (gebaut + getestet
       2026-09-25; gemeinsam durchgegangen + verstanden 2026-09-26)
6. [x] orders.py + execution.py + position.py — in Teilschritten (fertig 2026-10-11):
       [x] 6a config/settings.py (2026-09-26)
       [x] 6b orders.py (Order, make_order) + execution.py (Fill, fill_at_open), Engine
           darauf umgestellt (2026-09-26)
       [x] 6c position.py: Klasse Position (Einstiegspreis, P&L, Konto, Trade-Log in USD)
           — gebaut + getestet + verstanden 2026-10-11. R → 6e.
       [x] 6d Stop/Ziel innerhalb der Bar (execution.py; beide berührt → Stop zuerst)
           — fill_stop_or_target gebaut + getestet + verstanden 2026-10-11.
           Noch NICHT in der Engine (braucht den Stop aus 6e).
       [x] 6e in drei Teilen:
           [x] 6e-1 Vertrag: Signal (Ziel-Richtung, Stop, Faktor) aus generate_signal(bar,
                position); Engine Phase 1b = Stop/Ziel — gebaut + getestet + verstanden
                2026-10-11
           [x] 6e-2 CVD-Strategie: Stop aus 5m-Kerze der Absorption (Faktor 1,3); Ausstieg
                erkennen (position.qty == 0 → OBSERVE) → mehrere Trades pro Tag
                — gebaut + getestet + verstanden 2026-10-11
           [x] 6e-3 Trade-Log: R + Ausstiegsgrund (Stop/Ziel/Zwangsschluss)
                — gebaut + getestet + verstanden 2026-10-11
       [x] 6f Gesamtlauf Jul+Aug, Trade-Log auf Plausibilität prüfen
           — Export + Plausibilität + 3 Trades nachgerechnet + verstanden 2026-10-11
7. [x] analytics/ — in Teilschritten, alle gebaut + getestet + verstanden 2026-10-18:
       [x] 7a metrics: trade_stats + stats_table (gesamt/long/short/je Monat)
       [x] 7b metrics: equity_curve, drawdown, daily_pnl, sharpe, account_stats
       [x] 7c main_CVD.py: report() + format_table() → Terminal + results/strategy01_report.txt
       [x] 7d visualisation: plot_equity (Konto netto/brutto + Drawdown) — matplotlib
       [x] 7e visualisation: plot_r_histogram (R-Verteilung brutto/netto)
       [x] 7f visualisation: plot_trade_day (ein Tag: Preis + Trades + CVD, NY-Zeit)
       [x] 7g Doku: research_log.md angelegt, CLAUDE.md + Spec nachgezogen
   [ ] ← LÄUFT: Code-Durchgang + Doku (begonnen 2026-10-20), entlang der Daten, Stationen
       0–9 (Landkarte, getter, cleaner ×2, loader, processor, strategy, engine, analytics,
       Gesamtbild). Doku = Claude Doc "Trading-Engine — Code & Datenfluss":
       https://claude.ai/code/artifact/8bdbadd3-3f41-41a9-8a5c-13f68310efa8
       User schreibt jedes Kapitel SELBST, Claude prüft gegen den Code (schreibt keinen
       Kapiteltext). Pro Station: Konzept → Code in Stücken → echte Daten → Fragen →
       Kapitel → Prüfung. Am Code nichts ändern; Auffälliges → "Offene Punkte" im Doc.
       Roter Faden: Short 2026-07-02, Absorption 15:35 NY, Signal-Bar 15:36, Fill 15:37,
       Ziel 15:38. Erledigte Stationen: — (noch keine)
   [ ] Danach: Monte-Carlo (noch nichts gebaut); Kelly + Optimal-f in analytics/metrics.py
8. [ ] Optimierung: erst Out-of-Sample (train/test), später Walk-forward
       — NEUSTART 2026-11-21 (Monte-Carlo + Optimierung von vorne, in kleinen Schritten).
         Der erste Anlauf (Spec.md, AUDIT.md, tests/, leere monte_carlo/-Dateien) ist
         gelöscht und im Branch archiv/step8-v1 gesichert — nur zum Nachschlagen, NICHT
         darauf aufbauen. Gearbeitet wird weiter auf feature/step8-optimization.
       Was aus dem ersten Anlauf als WISSEN bleibt: research_log.md, Einträge 2026-11-16
       (Lookahead-Audit: kein Lookahead, Funde F1–F9; F2 und F3 betreffen den Optimierer).
       AAPL 1h 2024-11-18…2025-10-31 am 2026-11-16 nachgeladen, nur Integrität geprüft,
       UNGESEHEN (kein Lauf, kein Plot). Holdout oder Research: offen → bis dahin
       nicht anfassen. Alter Holdout 2026-08…10 ist kontaminiert (research_log.md).

## Aktueller Stand
- 2026-11-21 umbenannt: main.py → main_CVD.py, strategy/strategy_01.py → strategy/CVD.py,
  Klasse Strategy01 → CVD, strategy_01_spec.md → CVD_spec.md. Nur die Ergebnis-Dateien
  strategy01_* heißen weiter so. Ältere Commits, research_log.md (Einträge vor 2026-11-21)
  und der Branch archiv/step8-v1 nutzen noch die alten Namen.
- raw/ enthält BTCUSDT-aggTrades 2026-07 und 2026-08 als ZIP (je ~360 MB, darin je eine
  CSV mit ~2,07 GB) + .CHECKSUM, per getter.py geladen und verifiziert. Beide stehen im
  manifest.csv. Die alte manuell geladene CSV ist gelöscht → raw/ ist einheitlich.
- Der cleaner liest die CSV DIREKT aus der ZIP (pandas kann das), nie entpacken —
  sonst gäbe es wieder zwei Formen derselben Daten in raw/.
- Format der CSV manuell verifiziert: µs-Timestamps, kein Header, 8 Spalten.
- processed/ enthält für 2026-07 und 2026-08 je _trades.parquet (~210 MB) + _1min.parquet
  (44.640 Bars = 31 Tage × 1440, keine Minute fehlt). manifest.csv hat `rows` für beide.
  Verifiziert: Zeilen = `unzip | wc -l`, Volumen Bars = Trades, buy+sell = volume, OHLC
  konsistent, Käufer-Anteil ~50 %. Laufzeit cleaner: ~12 s pro Monat.
  (Aug: echte Rally 18.–21.08. von ~64.700 auf ~78.300 — kein Datenfehler.)
- Cleaner-Aufruf: `python -m data_getter.cleaner` (Symbol + Monate als Konstanten unten).
- VS Code: Interpreter muss auf `trading` stehen, sonst gelbe Import-Warnungen (Code läuft trotzdem).

## Für später (Walk-forward)
- Optimisation mechanism bauen

## Status
- Schritte 0–7 fertig, getestet und verstanden (Stand 2026-10-18). Offen: Schritt 8
  (Optimierung). engine/portfolio.py bleibt leer.
- ERGEBNISSE stehen ab 2026-10-18 in research_log.md (Baseline der CVD-Strategie Jul+Aug dort).
  Die Ergebnis-Zahlen unten in den Schritt-Notizen sind Bau-Historie.
- Conda-Env `trading` läuft (getestet mit `conda run -n trading`). requests + pyarrow
  am 2026-09-22 per pip nachinstalliert (pandas kam ebenfalls über pip); matplotlib 3.11
  am 2026-10-18 per pip.
- Schritt 3 gebaut + getestet: data/loader.py, engine/engine.py (Grundgerüst), main_CVD.py
  (`python main_CVD.py`). Verstanden und abgehakt.
- Schritt 4 gebaut + getestet: data/processor.py mit add_delta(), add_cvd(); in main_CVD.py
  eingebunden. Verstanden und abgehakt.
  - processor-Funktionen geben eine KOPIE zurück (keine versteckten Nebenwirkungen).
  - CVD wird TÄGLICH um 00:00 UTC zurückgesetzt (groupby Tag + cumsum) → Wert hängt nicht
    davon ab, ab welchem Monat geladen wird (getestet).
  - Feature-Regel: Wert in Bar i nur aus Bars ≤ i. Test dafür: Feature auf ersten N Bars
    == erste N Werte des Features auf allen Bars.
- Schritt 5 gebaut + getestet (2026-09-25), Durchsicht mit User 2026-09-26 → abgehakt:
  engine.validate_columns (Column-Contract), run_backtest(bars, strategy),
  strategy/CVD.py (Zustandsmaschine OBSERVE/WAIT/IN_TRADE + Event-Log
  strategy.events), main_CVD.build_features() (verdrahtet die processor-Kette).
  Tests (Scratchpad, nicht im Repo): 12 Szenarien + Mutationstest, Zusammenspiel auf
  Jul+Aug inkl. Präfix-Test über die ganze Kette und Start-Monat-Unabhängigkeit.
  Offene Annahmen + Wochenend-Frage: CVD_spec.md ("BITTE BESTÄTIGEN").
  - Signal = ZIEL-Position: LONG=1, FLAT=0, SHORT=-1 (Konstanten in base.py). Short erlaubt.
    Seit 6e-1 ist das Signal eine dataclass (base.Signal): target + bei Einstieg stop + reward_risk.
  - Parameter über __init__ (z.B. CVD(threshold=…)) → später Optimierung.
  - Strategie sieht nur die aktuelle Bar; Vergangenheit kommt als processor-Feature.
- CVD-Strategie (Klasse CVD) = Absorption (Trendfortsetzung, BOS/Swings auf 5m+1m, NY-Session).
  VERBINDLICHE Spezifikation + Bau-Checkliste: strategy/CVD_spec.md — vor jeder
  Arbeit an der CVD-Strategie lesen, erledigte Punkte dort abhaken.
  Exhaustion (Preis ↑/↓, CVD nicht) ist eine spätere, eigene Strategie.
- processor-Features für die CVD-Strategie (2026-09-25, gebaut + getestet): add_cvd_wicks()
  (cvd_open/high/low), add_ny_time() (Spalte time_ny), resample_5m() (eigener 5m-DataFrame
  mit known_at = Start + 4 min), attach_5m() (merge_asof, Präfix m5_; einzige Stelle, an
  der 5m-Features auf 1m kommen), add_swings() (Dojis überbrückt, swing_start),
  add_trend() (bos, trend). Täglicher CVD reicht (Levels nur aus der Session).
  2026-09-26: add_prev_close() (Entry nur bei FRISCHEM 1m-Durchbruch, Annahme 4) und
  CVD(trade_weekends=False) → nur Mo–Fr. Annahmen 1–6 in der Spec bestätigt.
- Engine = Funktion run_backtest(bars, strategy, settings). Phasen pro Bar: (1) die
  pending_order aus der VORIGEN Bar per fill_at_open zum open füllen (Slippage gegen uns,
  Gebühr), Position aus dem FILL nachführen; (1b, seit 6e-1) Stop/Ziel per
  fill_stop_or_target; (2) dann strategy.generate_signal(bar, position) auf die fertige Bar; make_order macht aus Ziel − Ist die Order (None, wenn schon am Ziel).
  Das Lookahead-Verbot steckt in dieser Reihenfolge. itertuples (Jul+Aug ~0,2 s).
  Seit 6e-2 liefert die CVD-Strategie Stop + Faktor 1,3 → Ausstieg per Stop/Ziel, sonst 16:29.
- Schritt 6a/6b (2026-09-26): Settings = @dataclass(frozen=True) (100.000 USD, 1 BTC fix,
  Tick 0,01, Slippage 10 Ticks, Gebühr 0,10 % Spot). Getestet (Scratchpad): 26 Tests inkl.
  neue vs. alte Engine (gleiche Fills/Zeiten, Preis genau ±0,10) + 3 Mutationen.
  Test-Falle: np.isclose hat relative Toleranz (~0,60 USD bei 60.000) → für Preise
  STRENG vergleichen (abs(a − b) < 1e-6), sonst fällt ein Slippage-Fehler nicht auf.
- Lookahead-Test: close(i) == open(i+1) bei ~50 % der BTC-Bars → Preis allein beweist
  nichts; Test an Bar mit close ≠ nächstem open bzw. über den Zeitstempel prüfen.
- Schritt 6c (2026-10-11, verstanden + abgehakt): engine/position.py = Trade (@dataclass) +
  Position (qty mit Vorzeichen, Einstieg gemerkt; balance ändert sich NUR beim Schließen
  → balance = Start + Σ net_pnl). Aufstocken/Umdrehen → ValueError (die CVD-Strategie tut das nie).
  run_backtest gibt jetzt die Position zurück (statt Fill-Liste). Getestet (Scratchpad):
  17 Unit-Tests + 4 Mutationen, alt vs. neu Jul+Aug (86 Fills = 43 Trades, Preise streng
  gleich), 1 Trade von Hand nachgerechnet.
  Ergebnis Jul+Aug (nur Zwangsschluss, noch kein Stop/Ziel): brutto −1.770, Gebühren
  5.723, netto −7.494 USD; 16 von 43 Trades netto im Plus.
- Schritt 6d (2026-10-11, verstanden + abgehakt): execution.fill_stop_or_target(bar, qty, stop,
  target, settings) → Fill | None. Stop zuerst; Stop: Berühren reicht, Gap → open, Slippage
  gegen uns. Ziel: Preis muss DURCH, genau zum Ziel, keine Slippage. Gebühr zentral in
  make_fill (auch fill_at_open nutzt sie; Ergebnis main_CVD.py unverändert). Getestet: 14
  Unit-Tests + 6 Mutationen (Scratchpad).
- Schritt 6e-1 (2026-10-11, verstanden + abgehakt): Signal reist als Order (stop, reward_risk) bis
  zum Fill; Position._open prüft (Stop+Faktor nur zusammen, Stop auf Verlustseite, sonst
  ValueError) und setzt Ziel = Fill ± Faktor × |Fill − Stop|. Engine Phase 1b nach Phase 1
  (Stop greift schon in der Einstiegs-Bar; Ausstieg zum open hat Vorrang). CVD-Strategie nur
  formal umgestellt (Signal(...), position ungenutzt) → Ergebnis Jul+Aug unverändert.
  Getestet: 16 Engine-Tests mit Skript-Strategie auf künstlichen Bars + 6 Mutationen.
- Schritt 6e-2 (2026-10-11, verstanden + abgehakt): processor add_5m_so_far (low/high_5m_so_far =
  cummin/cummax in der laufenden 5m-Kerze). CVD(tick_size, reward_risk=1.3,
  trade_weekends=False) — tick_size ohne Default, main gibt settings.tick_size. Stop =
  Extrem der Absorptions-5m-Kerze bis Entry-Minute ∓ 1 Tick; Stop jenseits des Schlusskurses
  → "verworfen: Stop jenseits des Einstiegs" (vom User bestätigt). Ausstiegs-Prüfung
  (IN_TRADE + qty 0) ganz OBEN in generate_signal, vor dem Session-Ende.
  Ergebnis Jul+Aug: 114 Trades (48 Ziel, 60 Stop, 6 Zwangsschluss), max 6/Tag; Trefferquote
  44,4 % ≈ Break-even brutto (43,5 %); brutto −409, Gebühren 15.231, netto −15.640 USD.
  Getestet: jeder Trade unabhängig nachgerechnet (Stop, Ziel, erster Treffer), Event- vs.
  Trade-Log, Präfix-Test ganze Kette, gezielter 16:29-Test, 6 Mutationen.
- Schritt 6e-3 (2026-10-11, verstanden + abgehakt): Fill.reason ("signal" = Order zum open,
  "stop", "ziel"), gesetzt in execution.make_fill-Aufrufern. Trade + exit_reason, stop,
  target, gross_r, net_r (Risiko = |Einstieg − Stop| × Menge; ohne Stop None). main_CVD.py zeigt
  Ausstiegsgründe + Ø R. Jul+Aug: stop 60, ziel 48, signal 6; Ø brutto +0,03 R, netto
  −1,78 R. Gebühren in R: Median 1,45, Mittel 1,81, max 10,5 (Stop 12 USD; 20 Trades mit
  Stop < 50 USD). Getestet: 8 Unit-Tests + jeder Trade nachgerechnet + 5 Mutationen.
- Schritt 6f (2026-10-11, verstanden + abgehakt): main.save_logs → results/strategy01_trades.csv +
  _events.csv (RESULTS_DIR in paths.py; Floats nur zur Ansicht auf 4 Stellen gerundet).
  Plausibel: Einstiege 09:46–16:28 NY, nur Mo–Fr, Ausstiege ≤ 16:30; Haltedauer Median
  9 min (Stop) / 6 min (Ziel); 6 Trades enden in der Einstiegs-Bar; Long 54 / Short 60,
  beide brutto ≈ 0 R; Jul brutto +0,13 R, Aug −0,06 R; bis 6 Trades/Tag. Drei Trades
  (erster Stop/Ziel/Zwangsschluss: 01.07. 12:22, 02.07. 15:37, 02.07. 16:20 NY) Minute
  für Minute nachgerechnet — Level, Absorption, Stop, frischer Durchbruch, Fill, Ziel, Ausstieg.
- Schritt 7 (2026-10-18, verstanden + abgehakt): analytics. Grundsätze: Eingang = Trade-Log
  als DataFrame IM SPEICHER (nicht die gerundete CSV); metrics rechnet nur, visualisation
  zeichnet nur, main_CVD.py entscheidet, was wohin gespeichert wird; strategie-neutral (nur
  Trade-Log-/Bar-Spalten). Entscheidungen, die Ergebnisse sonst still schönrechnen:
  - equity_curve beginnt mit dem Startkapital zum ersten Bar-Zeitstempel (sonst sieht der
    Drawdown einen Verlust im ERSTEN Trade nicht); Kontostand zum Ausstiegszeitpunkt.
  - drawdown = equity − equity.cummax() (laufendes Hoch, nicht equity.max() = Zukunft).
  - daily_pnl: ALLE UTC-Kalendertage, Tage ohne Trade = 0; sharpe = mean/std × √365
    (Krypto handelt täglich), in USD (bei fixer Größe = Rendite-Sharpe), risikofrei = 0.
  - Break-even-Quote = L / (W + L) aus Ø Gewinn W und Ø Verlust L; Verlierer = alle ≤ 0.
  Technik: Figure() direkt statt pyplot (kein globaler Zustand, kein plt.close nötig);
  Zeitachse im Tages-Chart braucht tz=NY in Locator UND Formatter (sonst UTC-Beschriftung);
  pandas 3: formatierte Text-Zeilen nicht nachträglich per .loc überschreiben (Arrow-Strings)
  → Tabelle zeilenweise neu bauen (main_CVD.format_table). Farben nach Rolle: netto blau,
  brutto orange, Stop rot / Ziel grün nur mit Text. Histogramm-Fächer um ¼ R zentriert
  (Stop bei −1,0006 R steht über −1).
  Getestet (Scratchpad): je Teilschritt Mini-Log von Hand + Randfälle + Mutationen
  (7a: 7, 7b: 8, 7f: 3, alle gefangen); echter Lauf: Zahlen == alte Version von main_CVD.py, letzter
  Equity-Wert == position.balance, Σ daily == Σ net_pnl, 62 Tage, Linien/Zählungen in den
  Grafiken == Daten, Bericht-Datei == Terminal-Ausgabe.
