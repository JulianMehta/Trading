# CLAUDE.md — Trading

Umgebung: Python 3.11, Conda-Env `trading` (immer zuerst `conda activate trading`), VS Code.
Libs: pandas, requests, pyarrow, python-dotenv.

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
- OUT OF SCOPE (spätere Fortsetzung, Strategy-Hedging): Pairs, Arbitrage, News-Trading.
  → engine/portfolio.py bleibt LEER (Multi-Positions-Logik; nicht befüllen).

## Code-Stil (Funktionen als Default)
- Default ist eine FUNKTION, nicht eine Klasse. Nicht alles in Klassen wickeln.
- Klasse NUR wenn BEIDES gilt: (1) hält Zustand, der sich über die Zeit ändert,
  UND (2) es gibt mehrere austauschbare Varianten. → Strategy (base ABC + konkret).
- Kleine Klasse ok für reinen Zustand: Position.
- `@dataclass` für reine Datenbündel ohne Verhalten: Order, Fill, Settings.
- Alles Zustandslose (laden, parsen, Features, Metriken) = Funktionen.

## Daten-Pipeline: drei Ebenen — "raw ist heilig"
1. raw/       ZIPs exakt wie heruntergeladen. UNVERÄNDERLICH, nie editieren/löschen.
                   Einzige Quelle der Wahrheit; extern sichern.
2. processed/ Geparste, getypte, kanonische Parquet-Dateien. Strategie-UNABHÄNGIG.
                   Einmal pro Symbol erzeugt und gespeichert.
3. Features (CVD…) Zur LAUFZEIT im Speicher berechnet. Strategie-spezifisch.
                   NICHT cachen → verhindert stale-cache-Bugs beim Weiterentwickeln.

## Daten-Details: Binance aggTrades (Fallstricke!)
- Quelle: data.binance.vision, monatliche ZIPs (NICHT die REST-API fürs Backfill).
  URL: /data/spot/monthly/aggTrades/<SYMBOL>/<SYMBOL>-aggTrades-<YYYY>-<MM>.zip
- Jede ZIP hat eine `.CHECKSUM` (SHA256) daneben.
- CSV hat KEINEN Header → `header=None`, Spalten selbst benennen:
  aggTradeId, price, qty, firstId, lastId, timestamp, isBuyerMaker, isBestMatch
- timestamp ist MIKROSEKUNDEN (seit 2025) → beim Parsen `unit="us"`, sonst falsches Datum.
- isBuyerMaker=True → der VERKÄUFER war der Aggressor (wichtig fürs CVD-Vorzeichen).
- aggTrades fasst Trades gleicher Preis/Seite/Zeit zusammen (firstId..lastId).

## Download-Integrität — "nichts geht verloren"
- Ein Getter PRO Provider (getter.py = Binance; später databento). Alle münden über
  cleaner.py in EIN kanonisches Format.
- Vier Eigenschaften im Download:
  1. Checksum prüfen: SHA256 der ZIP gegen die `.CHECKSUM`.
  2. Atomic write: erst in `.part` laden, erst nach bestandener Prüfung final umbenennen.
  3. Idempotent: existiert & gültig → überspringen (Skript jederzeit neustartbar).
  4. Manifest: manifest.csv (im Projekt-Root) mitschreiben (Symbol, Monat, Checksum, Zeilen, Datum).

## Datei-Landkarte (Ziel — wächst mit; NICHT alle Files sofort füllen)
- main.py                     Einstieg: verdrahtet config + Daten + Strategie + Engine + analytics.
- config/paths.py             Pfad-Konstanten (raw/, processed/, manifest.csv).
- config/settings.py          Startgeld, Slippage, Instrument-Defs. Konstanten / dataclass.
- data_getter/getter.py       Download der raw-ZIPs + Integrität (s.o.).
- data_getter/cleaner.py      raw-ZIP → kanonisches processed-Parquet (parsen, Header, sortieren).
- data/loader.py              Parquet → DataFrame. Stumpfes I/O, kein Feature-Kram.
- data/processor.py           Feature-Berechnung zur Laufzeit (add_cvd() …). Strategie-spezifisch.
- strategy/base.py            Abstrakte Basisklasse (ABC): generate_signal() + required_columns.
- strategy/strategy_01.py     Erste konkrete Strategie, erfüllt den base-Vertrag.
- engine/engine.py            row-by-row Loop; validiert Column-Contract; treibt den Fluss unten.
- engine/orders.py            Signal → genormte Order (dataclass).
- engine/execution.py         Fill simulieren (Slippage, überhaupt füllbar?).
- engine/position.py          Die EINE offene Position + Trade-Log + Equity (Zustand).
- analytics/metrics.py        Sharpe, Profit Factor … (Funktionen).
- analytics/visualisation.py  Equity-Kurve, P&L (Funktionen).
- raw/                        Enthält Rohe Daten von dem Daten-Anbieter
- processed/                  Enthält die verarbeiteten Roh-Daten

Fluss pro Bar: Strategie → SIGNAL → orders (Order) → execution (FILL, mit Slippage)
→ position/Konto aktualisieren → analytics.  (Signal = Absicht; Fill = was real geschah.)

## Build-Reihenfolge (Haken, wenn verstanden UND getestet)
1. getter.py: raw-ZIPs holen + verifizieren
2. cleaner.py: raw-ZIP → processed-Parquet
3. loader.py + engine-Grundgerüst: Parquet laden, row-by-row Loop
4. processor.py: erstes Feature (CVD)
5. base.py + strategy_01.py + Column-Contract-Validierung
6. orders.py + execution.py + position.py
7. analytics/
8. Optimierung: erst Out-of-Sample (train/test), später Walk-forward

## Aktueller Stand
- es liegt ein Monat-BTCUSDT-aggTrades-2026-08 Daten vor, die sind im korrekten Format

## Für später (Walk-forward)
- Erst auf 6–12 Monaten bauen/debuggen, dann Multi-Jahr.
- min ~100 Trades pro OOS-Fenster, 300+ kombiniert; WFE als Overfitting-Check;
  3:1–4:1 train:test; 2–4 Jahre Daten für mehrere Regimes.

## Status
- Alter Code bewusst gelöscht → Neuaufbau mit Verständnis. Leeres Datei-Gerüst steht.
- BTCUSDT aggTrades 2026-08 manuell geprüft: µs, kein Header, 8 Spalten bestätigt.