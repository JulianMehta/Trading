"""Ausfuehrungs-Einstellungen: alles, was einen Trade KOSTET oder seine GROESSE bestimmt.

Nicht hier: Strategie-Parameter (die gehen ueber den Konstruktor, z.B. Strategy01(...)).
Durch die Trennung laesst sich dieselbe Strategie unter verschiedenen Kosten testen.
"""

from dataclasses import dataclass


# frozen=True: waehrend eines Backtests duerfen sich die Kosten nie still aendern --
# ein versehentliches `settings.fee_rate = 0` bricht sofort mit einem Fehler ab.
# Varianten erzeugt man stattdessen neu: Settings(fee_rate=0.0005).
@dataclass(frozen=True)
class Settings:
    initial_capital: float = 100_000.0  # USD; reicht fuer 1 BTC Spot ohne Hebel
    qty: float = 1.0                    # Stueck pro Trade (BTC, Aktien), fix. Sizing kommt spaeter.
    tick_size: float = 0.01             # kleinster Preisschritt BTCUSDT und US-Aktien (NQ/ES anders)
    # In Ticks statt USD, damit die Angabe auch fuer NQ/ES taugt. Gilt fuer Market- und
    # Stop-Orders, immer GEGEN uns. Bewusst grosszuegig: Spread ist meist nur 1 Tick.
    slippage_ticks: int = 10
    # Anteil vom Handelswert (Preis x Menge), pro Seite. 0.001 = 0,10 % = Binance Spot
    # Taker. EIN Satz fuer alle Orders -- konservativ, auch fuer das Take-Profit (Limit).
    fee_rate: float = 0.001
    # Fester Betrag pro Order (USD), zusaetzlich zu fee_rate -- so rechnen Aktien-Broker
    # ("1 EUR pro Order"). 0 = nur prozentual (Binance).
    fee_per_fill: float = 0.0


# Apple bei einem Broker mit 1 EUR pro Order (hin + zurueck = 2 EUR).
AAPL_SETTINGS = Settings(
    qty=100.0,  # Aktien pro Trade, fix (~27.000-34.000 USD bei 270-345 USD je Aktie)
    # 2 Cent je Aktie und Seite: der Spread von AAPL ist meist 1 Cent, 1-2 Cent sind die
    # uebliche Annahme fuer sehr liquide Grosswerte -> 2 = mittel, eher vorsichtig.
    slippage_ticks=2,
    fee_rate=0.0,
    fee_per_fill=1.12,  # 1 EUR zum EUR/USD-Kurs 1,1183 (Yahoo, Schluss 30.10.2026)
)
