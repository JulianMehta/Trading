# strategy_01 — Absorption (Trendfortsetzung)

Quelle: Strategie-Beschreibung des Users (2026-09-24), präzisiert im Gespräch.
Diese Datei ist die verbindliche Regel-Grundlage. Jede Regel wird beim Bauen abgehakt.
Instrument Phase 1: BTCUSDT (Binance), Daten in UTC.

## Grundidee
Handelt Trendfortsetzungen. Im Pullback testet der Preis die "Verteidigungslinie" des
Trends (letztes Swing-Low im Uptrend bzw. Swing-High im Downtrend). Absorption: der CVD
macht dort ein neues Extrem (per Wick), der Preis NICHT → die Gegenbewegung wird
absorbiert, der Trend setzt sich wahrscheinlich fort.
- Uptrend: CVD unterschreitet sein Level, Preis nicht → LONG
- Downtrend: CVD überschreitet sein Level, Preis nicht → SHORT

## Zeit
- Rohdaten sind UTC. Umrechnung nach `America/New_York` per tz_convert (Sommerzeit
  automatisch) — NIE Stunden von Hand verschieben.
- Session 9:30–16:30 NY. Intraday-Strategie. Bar-Zeitstempel = Bar-START.
- Entry-Signale nur in den Bars 9:30–16:28 NY (Fill spätestens zum open 16:29).
  Die 16:29-Bar ist allein für den Zwangsschluss da (Entscheidung 2026-09-25).
- Swings und Trend (5m-BOS) laufen durchgehend, auch außerhalb der Session → Trend um
  9:30 = Ergebnis des letzten BOS davor, auch wenn der über Nacht war (Entscheidung
  2026-09-25). Nur der Trend reicht über die Session hinaus.
- Beobachtete Levels (und damit Absorption) dagegen NUR aus der Session (s. unten).
- Zwangsschluss: Strategie gibt in der 16:29-Bar FLAT → Fill zum open der 16:30-Bar.

## Timeframes
- Basis: 1-min-Bars (Engine-Loop). 5-min-Bars werden daraus resampled.
- LOOKAHEAD-REGEL: eine 5-min-Kerze ist erst ab der 1-min-Bar sichtbar, mit der sie
  ENDET (10:00–10:05 erst ab der 10:04-Bar). Eigener Lookahead-Test.

## Swings (identisch auf 1m und 5m)
- Swing-High: Up-Kerze (close > open), direkt gefolgt von Down-Kerze (close < open).
  Level = höheres `high` der beiden.
- Swing-Low: Down-Kerze, direkt gefolgt von Up-Kerze. Level = tieferes `low` der beiden.
- Doji (close == open) ist weder Up noch Down und wird beim Muster ÜBERSPRUNGEN:
  Up, Doji(s), Down = Swing-High; Down, Doji(s), Up = Swing-Low. Die Dojis dazwischen
  zählen beim Level mit (höchstes high / tiefstes low über ALLE Kerzen des Musters).
  (Entscheidung 2026-09-25)
- Bestätigt (= bekannt) ab dem Schluss der LETZTEN Kerze des Musters. Kein Lookahead.
- CVD-Level eines Swings: Swing-Low → tiefstes CVD-Tief aller Kerzen des Musters;
  Swing-High → höchstes CVD-Hoch (exakte Wicks, s. Daten). Liegt das Muster über dem
  CVD-Reset (00:00 UTC), ist der CVD-Level NaN (Werte nicht vergleichbar).
- Überlappende Swings sind gültig (Down, Up, Down → Swing-Low UND Swing-High).
- Kein Extrem-Kriterium: jedes Muster ist ein Swing (gemessen: ~46 % der 1m-, ~51 % der
  5m-Kerzen = jeder Richtungswechsel), relevant ist ohnehin nur der jeweils letzte.
  Swing-Highs und -Lows wechseln sich zwangsläufig ab.

## Trend (5m, Break of Structure)
- 5m-Kerze SCHLIESST über dem letzten Swing-High → Trend "up".
- 5m-Kerze SCHLIESST unter dem letzten Swing-Low → Trend "down".
- "Letzter Swing" = zuletzt bekannt, BEVOR die brechende Kerze begann. Irgendeine Kerze,
  die darüber/darunter schließt, reicht — sie muss kein neues Hoch/Tief oder eigenen
  Swing bilden. Ein Swing, den die Kerze selbst bestätigt, zählt erst für die folgenden
  Kerzen (Entscheidung 2026-09-25).
- Läuft durchgehend über den ganzen Datensatz; Trend um 9:30 = Ergebnis des letzten
  BOS davor. Vor dem ersten BOS im Datensatz: Trend unbekannt → keine Trades.

## Beobachtetes Level
- Uptrend: letztes (aktuellstes) 5m-Swing-Low. Downtrend: letztes 5m-Swing-High.
- NUR Swings aus der Session DESSELBEN Tages (entstanden ab 9:30 NY) zählen als Level.
  Swings von vor 9:30 bzw. vom Vortag werden nie beobachtet (Intraday-Strategie).
- Unterschreitet (Uptrend) bzw. überschreitet (Downtrend) der PREIS das Level per Wick,
  bevor Absorption erkannt wurde → Level "verbraucht", weiter mit dem nächsten Swing.

## Absorption-Erkennung (MINÜTLICH)
Nach jeder 1-min-Bar (Uptrend; Downtrend gespiegelt):
- Level noch nicht verbraucht UND CVD-Tief dieser Minute < CVD-Level des Swings
  → Absorption erkannt.
- Verletzen Preis UND CVD ihr Level in DERSELBEN Minute → keine Absorption
  (Preis hat nachgezogen) → Level verbraucht.
- Jede Kerze nach dem Swing zählt als Test (keine Nähe-Bedingung).

## Entry (1m)
- Bei Erkennung: letztes 1m-Swing-High (Uptrend) bzw. 1m-Swing-Low (Downtrend)
  festhalten. Wird während des Wartens NICHT verschoben.
- Entry-Signal, sobald eine 1m-Kerze über (Uptrend) / unter (Downtrend) diesem Level
  SCHLIESST (1m-BOS in Trendrichtung) — nur in den Bars 9:30–16:28 NY.
- Fill: open der nächsten 1m-Bar (+ Slippage). Entspricht "beim Schluss" (close und
  nächstes open sind bei BTC gleich oder ~1 Cent auseinander), aber ohne Lookahead.

## Invalidierung (während auf den 1m-Entry gewartet wird)
1. Neuer 5m-BOS gegen den Trend → Setup verworfen, Trend wechselt.
2. Preis verletzt das beobachtete 5m-Level doch noch per Wick → Setup verworfen.
- Danach normal weiter mit dem nächsten relevanten Swing.
- Neuer Test desselben Levels ohne Invalidierung: der ursprüngliche Absorption-
  Referenzpunkt bleibt maßgeblich (kein Update).

## Risk-Management
- Stop-Loss (Long): 1 Tick unter dem tiefsten Tief der 5m-Kerze, in der die Absorption
  erkannt wurde — so wie es beim Entry bekannt ist (Entry nach Ende der Kerze: ihr
  endgültiges Tief; Entry innerhalb derselben Kerze: ihr Tief bis zur Entry-Minute).
  Short gespiegelt (1 Tick über dem Hoch).
- Liegt der Stop beim Entry-Signal NICHT jenseits des Schlusskurses (der Preis ist während
  des Wartens schon über das Extrem der Kerze gelaufen), wird das Setup verworfen
  ("verworfen: Stop jenseits des Einstiegs") — ein Stop auf der Gewinnseite ist unmöglich.
  Beispiel: Short 09.07. 13:02 NY (Stop 62.739,67, Einstieg ~62.754). Jul+Aug: 1 Fall.
  (Entscheidung 2026-10-11, vom User bestätigt. Verworfene strengere Alternative: schon
  verwerfen, sobald der Preis während des Wartens das Extrem der Kerze überschreitet.)
- Tick = 0,01 USD (BTCUSDT), als Parameter (NQ/ES später anders).
- Take-Profit: 1,3 × Stop-Distanz vom Entry-Preis.
- Nur 1 Trade gleichzeitig. Zwangsschluss 16:30 NY (s. Zeit).
- Stop und Ziel in DERSELBEN 1m-Bar berührt → Stop gilt als zuerst (konservativ).
- Stop/Ziel werden INNERHALB der Bar ausgeführt (high/low), nicht zum nächsten open →
  Signal muss Stop + Ziel mitliefern; base.py-Vertrag wird dafür erweitert (Schritt 6).
- Fill-Regeln innerhalb der Bar (Entscheidung 2026-10-11, execution.fill_stop_or_target):
  Stop: Berühren reicht (Long: low ≤ Stop), Fill = Stop − Slippage. Öffnet die Bar schon
  jenseits des Stops (Gap) → Fill zum open − Slippage (den Stop-Preis gab es nie).
  Ziel (Limit): Preis muss DURCH (Long: high > Ziel), Fill genau zum Ziel, keine Slippage
  (nur berührt kann heißen: bloß die Orders vor uns in der Warteschlange wurden gefüllt).

## Daten, die die Strategie braucht
- Täglicher CVD, Reset 00:00 UTC (= bestehendes add_cvd). Reicht, weil der Reset
  außerhalb der Session liegt und Levels nur aus der Session stammen → Swing und Test
  liegen immer im selben CVD-Tag. (Entscheidung 2026-09-25; vorher "durchgehend" geplant.)
- Exakte CVD-Wicks: cleaner speichert pro 1m-Bar delta_high / delta_low (maximaler
  Ausschlag des laufenden Deltas innerhalb der Minute, inkl. Startpunkt 0).
  processor: cvd_open = cvd - delta; cvd_high = cvd_open + delta_high;
  cvd_low = cvd_open + delta_low.

## Bau-Reihenfolge
- [x] cleaner: delta_high, delta_low (+ neu laufen lassen) — 2026-09-24
- [x] processor: cvd_open/high/low (auf dem täglichen CVD) — add_cvd_wicks(), 2026-09-25
- [x] processor: NY-Zeit — add_ny_time() → Spalte time_ny, 2026-09-25
- [x] processor: 5m-Bars, lookahead-sicher auf 1m gelegt — resample_5m() + attach_5m()
      (merge_asof, Präfix m5_), 2026-09-25
- [x] processor: Swings 1m + 5m (inkl. CVD-Level) — add_swings(), 2026-09-25
- [x] processor: BOS + Trend (5m) — add_trend() (Spalten bos, trend), 2026-09-25.
      Gemessen Jul+Aug: ~28 Trendwechsel/Tag; Warm-up nach 4 5m-Kerzen eingeschwungen.
- [x] strategy_01: Zustandsmaschine (beobachten → Absorption → warten → Entry / Invalidierung)
      — Strategy01 (OBSERVE/WAIT/IN_TRADE), 2026-09-25. Ausstieg vorerst NUR per
      16:29-Zwangsschluss. Jul+Aug: 101 Absorptionen, 61 Entries, 40 verworfen.
- [x] Wochenende: trade_weekends-Parameter (Default False) — 2026-09-26. Getestet:
      True == alter Code, Default = keine Wochenend-Events + Wochentage unverändert.
- [x] Annahme 4: frischer Durchbruch beim Entry — 2026-09-26. processor add_prev_close(),
      strategy breaks_out() (ersetzt closes_beyond). Mo–Fr Jul+Aug: 80 Absorptionen,
      43 Entries (35 wie vorher, 8 weggefallen, 8 neu), 37 verworfen.
- [x] Schritt 6: Orders + Ausführung mit Stop/Ziel intrabar, Position, 16:30-Schluss
      — fertig, getestet + verstanden 2026-10-11
      (6a settings + 6b Order/Fill mit Slippage und Gebühr erledigt 2026-09-26;
      6c Position, 6d Stop/Ziel-Fill, 6e Stop/Ziel in der Strategie + R und Ausstiegsgrund
      im Trade-Log, 6f Gesamtlauf geprüft 2026-10-11; Teilschritte siehe CLAUDE.md)
      Ergebnisse der Strategie (Kennzahlen, Erkenntnisse): research_log.md im Projekt-Root.
      - Die Strategie muss erfahren, dass die Engine die Position per Stop/Ziel geschlossen
        hat (sonst bleibt sie in IN_TRADE und meldet weiter LONG → Wieder-Einstieg!).
        → erledigt 6e-1/6e-2: generate_signal(bar, position), Ausstieg an position.qty == 0.
      - Stop braucht das laufende Tief/Hoch der 5m-Kerze, in der die Absorption lag, bis
        zur Entry-Minute → erledigt 6e-2: processor add_5m_so_far (low/high_5m_so_far).

## Geklärt (2026-09-25)
- Absorption vor 9:30 erkannt und 1m-BOS ebenfalls vor 9:30 → Setup VERFÄLLT
  (es wird nicht auf einen neuen 1m-BOS ab 9:30 gewartet).
- Nach einem Trade darf dasselbe 5m-Level KEIN weiteres Setup auslösen (Level verbraucht).

## Code-Abgleich (2026-10-11) — so gewollt, vom User bestätigt
Code gegen Spec Punkt für Punkt geprüft: stimmt überein. Drei Folgen, gemessen Jul+Aug:
- Keine Nähe-Bedingung: bei der Absorption liegt der Preis (Wick) im Median 95 USD vom
  Level entfernt (≈ eine 5m-Kerze in der Session, ~99 USD), ein Viertel < 51 USD.
- Kein "frischer" CVD-Bruch nötig: lag der CVD schon jenseits des CVD-Levels, während der
  Trend andersherum war, feuert die Absorption in der ersten Minute des neuen Trends
  (12 von 80 Absorptionen, davon 7 Entries).
- Bis Schritt 6e höchstens 1 Trade/Tag (IN_TRADE bis 16:29): 43 Entries an 44
  Handelstagen. "~21 Trades/Monat" (s. Wochenende) gilt nur für diesen Stand.

## Annahmen beim Bau der Zustandsmaschine (2026-09-25) — BESTÄTIGT 2026-09-26
1. "Session-Swing" = die ERSTE Kerze des Swing-Musters liegt ab 9:30 NY desselben Tages
   (Muster 9:25+9:30 zählt nicht). Dafür liefert add_swings die Spalte swing_start.
2. Verbrauch durch den Preis wird IMMER mitgeführt, auch wenn das Level gerade nicht
   beobachtet wird (anderer Trend, Setup läuft, im Trade).
3. Ein Level löst höchstens EIN Setup aus — auch nach einer Invalidierung, nicht nur
   nach einem Trade.
4. Die Entry-Prüfung beginnt mit der Bar NACH der Absorption-Bar. Referenz = letztes
   1m-Swing, das bei der Erkennung bekannt ist — auch eines, das die Absorption-Bar
   selbst bestätigt (Jul+Aug: 30 von 101 Absorptionen).
   ERGÄNZT 2026-09-26: Der Entry verlangt einen FRISCHEN Durchbruch — ein Schluss
   jenseits der Referenz zählt nur, wenn der vorige Schluss noch diesseits lag.
   Grund: bei 10 von 101 Absorptionen lag der Schluss schon jenseits, alle 10 wurden
   im Median nach 1 Minute zum Entry, ohne dass ein 1m-BOS stattfand.
5. Invalidierung und Entry in derselben Bar → Invalidierung gewinnt (konservativ).
   (Jul+Aug: 0 von 40 Verwerfungen betroffen.)
6. "Weiter mit dem nächsten Swing" = mit dem nächsten NEU entstehenden Swing; ältere
   Swings werden nicht wieder aktiviert.

## Wochenende (Entscheidung 2026-09-26)
- Nur Mo–Fr (Wochentag in NY-Zeit). Parameter Strategy01(trade_weekends=False).
  Sa/So startet keine Session; Buchführung (1m-Swings, Trend) läuft trotzdem durch.
- Grund: NY-Session am Wochenende hat ~1/3 Volumen und ~1/3 Spanne (Median/Minute),
  ohne offenen US-Markt keine Bedeutung als Zeitfenster; konsistent mit NQ/ES später.
- Folge: ~21 Trades/Monat → für 300+ OOS-Trades ~14 Monate Daten nötig.

## Ausführung (Entscheidungen 2026-09-26, Werte in config/settings.py)
- Gebühr 0,10 % vom Handelswert pro Seite (Binance Spot Taker), EIN Satz für alle
  Orders (auch Take-Profit). Parameter → Futures (0,05 %) als Variante rechenbar.
  Achtung: Median-Stop ~0,139 % → Gebühren hin+zurück ≈ 1,4 R.
  Gemessen mit echten Stops (6e-2, 114 Trades Jul+Aug): Median-Stop 92 USD, Gebühren
  Median 129 USD ≈ 1,4 R. Ein Ziel-Treffer (+1,3 R brutto) ist erst ab ~97 USD
  Stop-Abstand netto positiv (18 von 48 Ziel-Treffern).
- Slippage 10 Ticks (0,10 USD) pro Market-/Stop-Order, immer gegen uns.
- Positionsgröße fix 1 BTC, Startkapital 100.000 USD. Trade-Log zusätzlich in R.
- Take-Profit vom ECHTEN Fill-Preis: Strategie liefert Stop + Faktor 1,3, die Engine
  rechnet das Ziel nach dem Fill (Ziel = Fill ± 1,3 × |Fill − Stop|).
