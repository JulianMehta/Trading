"""Order -> Fill: simuliert, was an der Boerse tatsaechlich passiert waere.

Hier sitzen die Kosten eines Trades: Slippage (schlechterer Preis) und Gebuehr.
Zwei Arten zu fuellen:
- fill_at_open: eine Order aus der VORIGEN Bar, zum open dieser Bar (Einstieg, Zwangsschluss).
- fill_stop_or_target: Stop/Ziel liegen schon an der Boerse und werden INNERHALB der Bar
  ausgeloest (aus high/low).
Jeder Fill traegt seinen Grund (reason) -- so steht im Trade-Log, WARUM ein Trade endete,
ohne es spaeter aus dem Preis erraten zu muessen.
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
    # "signal" = Order aus einem Strategie-Signal, zum open gefuellt (Einstieg, Zwangsschluss)
    # "stop" / "ziel" = innerhalb der Bar ausgeloest (fill_stop_or_target)
    reason: str


def make_fill(bar, side: int, qty: float, price: float, settings: Settings, reason: str) -> Fill:
    # Gebuehr vom Handelswert (Preis x Menge) plus fester Betrag pro Order, fuer JEDE Art
    # von Fill gleich -- deshalb steht die Formel nur hier und nicht in jeder Fill-Funktion.
    fee = price * qty * settings.fee_rate + settings.fee_per_fill
    return Fill(timestamp=bar.timestamp, side=side, qty=qty, price=price, fee=fee, reason=reason)


def fill_at_open(order: Order, bar, settings: Settings) -> Fill:
    # Die Order wurde in der VORIGEN Bar beschlossen -> frueheste reale Ausfuehrung ist
    # der open DIESER Bar (die Engine ruft das in Phase 1 auf).
    # Slippage wirkt immer GEGEN uns: kaufen (side +1) -> teurer, verkaufen (-1) ->
    # billiger. Das Vorzeichen von side erledigt beide Faelle ohne if.
    slippage = settings.slippage_ticks * settings.tick_size
    price = bar.open + order.side * slippage
    return make_fill(bar, order.side, order.qty, price, settings, "signal")


def fill_stop_or_target(bar, qty: float, stop: float, target: float,
                        settings: Settings) -> Fill | None:
    # qty = offener Bestand MIT Vorzeichen (Position.qty): +1 long, -1 short.
    # Rueckgabe None = weder Stop noch Ziel in dieser Bar erreicht.
    direction = 1 if qty > 0 else -1
    side = -direction  # schliessen = Gegenrichtung (Long verkauft, Short kauft)

    # Stop ZUERST pruefen: sind in derselben Bar beide erreicht, verraet OHLC nicht, was
    # zuerst kam -> konservativ den Verlust annehmen (Spec).
    # Beruehren reicht: die Stop-Order wird beim ersten Handel zum Stop-Preis ausgeloest.
    stop_hit = bar.low <= stop if direction == 1 else bar.high >= stop
    if stop_hit:
        # Gap: oeffnet die Bar schon jenseits des Stops, gab es den Stop-Preis nie --
        # gefuellt wird zum schlechteren open. Dann Slippage gegen uns wie bei jeder
        # Market-Order (side -1 -> billiger verkauft, +1 -> teurer gekauft).
        worst = min(stop, bar.open) if direction == 1 else max(stop, bar.open)
        price = worst + side * settings.slippage_ticks * settings.tick_size
        return make_fill(bar, side, abs(qty), price, settings, "stop")

    # Ziel = Limit-Order: keine Slippage, aber der Preis muss DURCH das Ziel (> statt >=).
    # Nur beruehrt kann heissen, dass bloss die Orders VOR uns in der Warteschlange dran waren.
    target_hit = bar.high > target if direction == 1 else bar.low < target
    if target_hit:
        return make_fill(bar, side, abs(qty), target, settings, "ziel")
    return None
