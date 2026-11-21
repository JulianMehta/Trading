"""Die EINE Position + Konto + Trade-Log: der Zustand, den die Fills veraendern.

Die Engine reicht jeden Fill hierher. Ein Fill bei flacher Position ist ein Einstieg und
wird nur gemerkt; der Fill, der die Position wieder schliesst, macht daraus einen Trade
(eine Zeile im Trade-Log) und bucht dessen Netto-Ergebnis aufs Konto.
Die offene Position haelt auch ihren Stop und ihr Ziel; die Engine prueft beide in jeder
Bar (execution.fill_stop_or_target). Das Trade-Log zeigt zusaetzlich den Ausstiegsgrund
und das Ergebnis in R (Vielfache des Risikos bis zum Stop).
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
    exit_reason: str  # Grund des schliessenden Fills: "stop", "ziel" oder "signal"
    stop: float | None    # wie beim Einstieg gesetzt; None = Trade ohne Stop
    target: float | None
    # R = Ergebnis / Risiko, Risiko = |Einstieg - Stop| x Menge (beim Einstieg festgelegt).
    # Unabhaengig von der Positionsgroesse -- auch die Gebuehren in R bleiben gleich, wenn
    # man spaeter anders dimensioniert. Ohne Stop kein Risiko -> None.
    gross_r: float | None
    net_r: float | None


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
        # Stop/Ziel der offenen Position; None = keine (dann prueft die Engine nichts).
        self.stop = None
        self.target = None
        self.trades: list[Trade] = []

    def apply_fill(self, fill: Fill, stop: float | None = None,
                   reward_risk: float | None = None) -> None:
        # stop/reward_risk zaehlen nur beim Einstieg (kommen aus der Order). Ein Fill, der
        # schliesst (Zwangsschluss, Stop, Ziel), bringt keine mit.
        if self.qty == 0:
            self._open(fill, stop, reward_risk)
            return
        direction = 1 if self.qty > 0 else -1
        # Schliessen = Gegenrichtung UND genau die offene Menge. Alles andere waere
        # Aufstocken, Teilschliessen oder direktes Umdrehen (LONG -> SHORT = 2 BTC) --
        # das erzeugt die CVD-Strategie nie, also hier laut abbrechen, statt still einen
        # falschen Einstiegspreis weiterzufuehren.
        if fill.side == direction or fill.qty != abs(self.qty):
            raise ValueError(f"{fill} passt nicht zur offenen Position ({self.qty:+} BTC)")
        self._close(fill, direction)

    def _open(self, fill: Fill, stop: float | None, reward_risk: float | None) -> None:
        if (stop is None) != (reward_risk is None):
            raise ValueError(f"Stop und Faktor nur zusammen: stop={stop}, reward_risk={reward_risk}")
        # Der Stop muss auf der VERLUST-Seite liegen (Long: unter dem Einstieg). Sonst waere
        # der "Stop" sofort ein Gewinn und das Ziel laege auf der falschen Seite -> laut
        # abbrechen statt still Unsinn zu handeln.
        if stop is not None and (fill.price - stop) * fill.side <= 0:
            raise ValueError(f"Stop {stop} liegt nicht auf der Verlustseite des Einstiegs {fill.price}")
        self.qty = fill.side * fill.qty
        self.entry_time = fill.timestamp
        self.entry_price = fill.price
        self.entry_fee = fill.fee
        self.stop = stop
        if stop is not None:
            # Vom ECHTEN Fill-Preis (inkl. Slippage) aus: Risiko = Abstand Fill -> Stop,
            # Ziel = reward_risk x dieses Risiko in die andere Richtung.
            self.target = fill.price + fill.side * reward_risk * abs(fill.price - stop)

    def _close(self, fill: Fill, direction: int) -> None:
        # qty traegt das Vorzeichen: Long (+1) verdient an steigenden, Short (-1) an
        # fallenden Preisen -- EINE Formel fuer beide Richtungen, kein if.
        gross_pnl = (fill.price - self.entry_price) * self.qty
        fees = self.entry_fee + fill.fee
        risk = None if self.stop is None else abs(self.entry_price - self.stop) * abs(self.qty)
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
            exit_reason=fill.reason,
            stop=self.stop,
            target=self.target,
            gross_r=None if risk is None else gross_pnl / risk,
            net_r=None if risk is None else (gross_pnl - fees) / risk,
        ))
        self.balance += gross_pnl - fees
        # Zurueck auf flat: der naechste Fill ist wieder ein Einstieg.
        self.qty = 0.0
        self.entry_time = None
        self.entry_price = None
        self.entry_fee = 0.0
        self.stop = None
        self.target = None
