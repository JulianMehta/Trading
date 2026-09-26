"""Order -> Fill: simuliert, was an der Boerse tatsaechlich passiert waere.

Hier sitzen die Kosten eines Trades: Slippage (schlechterer Preis) und Gebuehr.
Stand Schritt 6b: nur der Fill zum open. Stop/Ziel innerhalb der Bar folgt in 6d.
"""

from dataclasses import dataclass

import pandas as pd

from config.settings import Settings
from engine.orders import Order


@dataclass
class Fill:
    timestamp: pd.Timestamp  # Bar, in der ausgefuehrt wurde
    side: int                # +1 gekauft, -1 verkauft
    qty: float               # BTC, immer positiv
    price: float             # tatsaechlicher Preis INKL. Slippage
    fee: float               # USD


def fill_at_open(order: Order, bar, settings: Settings) -> Fill:
    # Die Order wurde in der VORIGEN Bar beschlossen -> frueheste reale Ausfuehrung ist
    # der open DIESER Bar (die Engine ruft das in Phase 1 auf).
    # Slippage wirkt immer GEGEN uns: kaufen (side +1) -> teurer, verkaufen (-1) ->
    # billiger. Das Vorzeichen von side erledigt beide Faelle ohne if.
    slippage = settings.slippage_ticks * settings.tick_size
    price = bar.open + order.side * slippage
    # Gebuehr vom Handelswert (Preis x Menge) -- beim Kauf wie beim Verkauf.
    fee = price * order.qty * settings.fee_rate
    return Fill(timestamp=bar.timestamp, side=order.side, qty=order.qty, price=price, fee=fee)
