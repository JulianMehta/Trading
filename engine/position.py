"""Die EINE Position + Konto + Trade-Log: der Zustand, den die Fills veraendern.

Die Engine reicht jeden Fill hierher. Ein Fill bei flacher Position ist ein Einstieg und
wird nur gemerkt; der Fill, der die Position wieder schliesst, macht daraus einen Trade
(eine Zeile im Trade-Log) und bucht dessen Netto-Ergebnis aufs Konto.
Stand Schritt 6c: Ergebnisse in USD. R (Ergebnis / Risiko bis zum Stop) kommt mit 6e --
vorher gibt es keinen Stop, durch dessen Abstand man teilen koennte.
"""

from dataclasses import dataclass

import pandas as pd

from engine.execution import Fill


@dataclass
class Trade:
    # Eine abgeschlossene Runde, Einstieg bis Ausstieg. Preise aus den Fills, also
    # inkl. Slippage -- das Trade-Log zeigt, was real geschah, nicht was geplant war.
    direction: int  # +1 long, -1 short
    qty: float      # BTC, immer positiv
    entry_time: pd.Timestamp
    entry_price: float
    exit_time: pd.Timestamp
    exit_price: float
    gross_pnl: float  # USD, nur die Preisbewegung
    fees: float       # USD, Einstieg + Ausstieg zusammen
    net_pnl: float    # USD, gross_pnl - fees = was auf dem Konto ankommt


class Position:
    def __init__(self, initial_capital: float):
        # Konto in USD. Aendert sich NUR, wenn ein Trade schliesst -> immer gilt:
        # balance = Startkapital + Summe aller net_pnl. So laesst sich pruefen, dass
        # nebenher nichts verloren geht oder doppelt gebucht wird.
        self.balance = initial_capital
        # Bestand in BTC mit Vorzeichen: +1.0 long, -1.0 short, 0.0 flat.
        self.qty = 0.0
        # Der offene Einstieg -- erst beim Schliessen wird daraus ein Trade.
        self.entry_time = None
        self.entry_price = None
        self.entry_fee = 0.0  # gemerkt, abgebucht wird sie erst mit dem Trade
        self.trades: list[Trade] = []

    def apply_fill(self, fill: Fill) -> None:
        if self.qty == 0:
            self._open(fill)
            return
        direction = 1 if self.qty > 0 else -1
        # Schliessen = Gegenrichtung UND genau die offene Menge. Alles andere waere
        # Aufstocken, Teilschliessen oder direktes Umdrehen (LONG -> SHORT = 2 BTC) --
        # das erzeugt Strategy01 nie, also hier laut abbrechen, statt still einen
        # falschen Einstiegspreis weiterzufuehren.
        if fill.side == direction or fill.qty != abs(self.qty):
            raise ValueError(f"{fill} passt nicht zur offenen Position ({self.qty:+} BTC)")
        self._close(fill, direction)

    def _open(self, fill: Fill) -> None:
        self.qty = fill.side * fill.qty
        self.entry_time = fill.timestamp
        self.entry_price = fill.price
        self.entry_fee = fill.fee

    def _close(self, fill: Fill, direction: int) -> None:
        # qty traegt das Vorzeichen: Long (+1) verdient an steigenden, Short (-1) an
        # fallenden Preisen -- EINE Formel fuer beide Richtungen, kein if.
        gross_pnl = (fill.price - self.entry_price) * self.qty
        fees = self.entry_fee + fill.fee
        self.trades.append(Trade(
            direction=direction,
            qty=abs(self.qty),
            entry_time=self.entry_time,
            entry_price=self.entry_price,
            exit_time=fill.timestamp,
            exit_price=fill.price,
            gross_pnl=gross_pnl,
            fees=fees,
            net_pnl=gross_pnl - fees,
        ))
        self.balance += gross_pnl - fees
        # Zurueck auf flat: der naechste Fill ist wieder ein Einstieg.
        self.qty = 0.0
        self.entry_time = None
        self.entry_price = None
        self.entry_fee = 0.0
