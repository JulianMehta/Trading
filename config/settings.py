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
    qty: float = 1.0                    # BTC pro Trade, fix. Sizing kommt spaeter.
    tick_size: float = 0.01             # kleinster Preisschritt BTCUSDT (NQ/ES spaeter anders)
    # In Ticks statt USD, damit die Angabe auch fuer NQ/ES taugt. Gilt fuer Market- und
    # Stop-Orders, immer GEGEN uns. Bewusst grosszuegig: Spread ist meist nur 1 Tick.
    slippage_ticks: int = 10
    # Anteil vom Handelswert (Preis x Menge), pro Seite. 0.001 = 0,10 % = Binance Spot
    # Taker. EIN Satz fuer alle Orders -- konservativ, auch fuer das Take-Profit (Limit).
    fee_rate: float = 0.001
