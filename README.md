# Trading — an event-driven backtesting engine for order-flow strategies

A small, readable backtesting engine for **one instrument** that steps through
**1-minute bars** one at a time. It was built to test order-flow ideas (CVD now; OFI and VPIN
are the direction) on Binance aggTrades, where every trade is tagged with its aggressor side.
Hourly stock bars from Yahoo Finance work too.

**Status: v0.1.** This is a research and learning project, not a finished product. It works,
and the numbers below are reproducible. Read [Known limitations](#known-limitations-v01) before
you rely on it.

> **Language note:** code comments, console output and the research notes are in **German**.
> Names of functions, variables and columns are English.

> **Disclaimer:** for research and education only. This is not financial advice. A backtest is
> not live trading. Real fills, fees and latency differ, and past results say nothing about
> future ones. Use at your own risk.

## Design principles

- **No lookahead by construction.** Every bar runs in three fixed phases
  ([engine/engine.py](engine/engine.py)):
  1. fill the order from the *previous* bar at *this* bar's open, plus slippage
  2. check stop and target of the open position inside the bar (high/low)
  3. show the finished bar to the strategy, which returns a signal

  So a signal can never be filled in the bar that produced it.
- **The strategy sees one bar, never the whole DataFrame.** Anything it needs from the past
  arrives as a precomputed column from [data/processor.py](data/processor.py). Every feature
  there uses only data up to and including its own bar. The one documented exception is
  `bars_left`, which counts the bars left in the trading day. That number comes from the
  exchange calendar and reveals no price.
- **Conservative fills** ([engine/execution.py](engine/execution.py)):
  - If stop and target are both touched in the same bar, the stop counts first.
  - If the bar opens beyond the stop (a gap), the fill is at the open.
  - The target is a limit order: price must trade *through* it, and the fill gets no
    slippage.
- **Costs are explicit** in [config/settings.py](config/settings.py): slippage in ticks (always
  against you), a fee rate on traded value, and an optional fixed fee per fill.
- **Column contract.** A strategy declares the columns it reads. The engine checks them before
  the run instead of crashing at bar 40,000.
- **Three data layers.**
  1. `raw/` keeps the files exactly as downloaded. They are never edited, and every Binance file
     is checked against its SHA256 checksum.
  2. `processed/` holds canonical Parquet files that don't depend on any strategy.
  3. Features are computed in memory at runtime and never cached.

## Installation

Requires Python 3.11. Run everything from the project root.

```bash
git clone https://github.com/JulianMehta/Trading.git
cd Trading

# either conda ...
conda env create -f environment.yml
conda activate trading

# ... or a plain virtual environment
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Versions are pinned exactly in [requirements.txt](requirements.txt). The results in
[research_log.md](research_log.md) were produced with these versions.

## Data

The repository contains **no market data**, because of file size and the data providers'
terms. You download it yourself.

| Source | What | Size | Notes |
|---|---|---|---|
| [Binance public data](https://data.binance.vision) | Spot aggTrades, one ZIP per month | ~360 MB per month (BTCUSDT) | **Only months from 2025-01 onward.** Older files use millisecond timestamps, which v0.1 rejects. |
| Yahoo Finance (via `yfinance`) | 1-hour stock bars | small | Yahoo serves 1h bars only for roughly the last 730 days. |

The cleaner turns one Binance month into a trade Parquet (~210 MB) and a 1-minute bar Parquet
(~3 MB). Building the bars needs about 1 GB of RAM. All timestamps are UTC, and a bar's
timestamp is its **start**. A minute without trades gets no bar.

**Choosing symbol and months.** v0.1 has no command-line options. You edit the constants at the
bottom of each script:

| Data | Edit these constants |
|---|---|
| Binance | `SYMBOL` / `MONTHS` in [data_getter/getter.py](data_getter/getter.py), [data_getter/cleaner.py](data_getter/cleaner.py) and [main_CVD.py](main_CVD.py) |
| Yahoo | `START` / `END` in [data_getter/yahoo_getter.py](data_getter/yahoo_getter.py), the file name at the end of `cleaner.py`, and `MONTHS` in [main_mean_reg.py](main_mean_reg.py) |

`manifest.csv` is a download log. Each successful download appends a row with its checksum.

## Quickstart

```bash
python -m data_getter.getter     # downloads BTCUSDT 2026-07 and 2026-08 into raw/ (~720 MB)
python -m data_getter.cleaner    # builds processed/ (trade + 1-minute bar Parquets)
python main_CVD.py               # runs the CVD strategy, prints a report
```

The report and the following files land in `results/`:

- `cvd_report.txt`
- `cvd_trades.csv` (trade log)
- `cvd_events.csv` (every state change of the strategy, with its reason)
- `cvd_equity.png` (equity and drawdown)
- `cvd_r.png` (distribution of results in R)
- `cvd_day_2026-07-02.png` (one day with its trades)

Optional, the stock example:

```bash
python -m data_getter.yahoo_getter   # AAPL 1h bars 2025-11 .. 2026-10 into raw/
python -m data_getter.cleaner        # also builds the AAPL Parquets
python main_mean_reg.py              # two mean-reversion variants side by side
```

## Project layout

| Folder | Purpose |
|---|---|
| `config/` | Paths (`paths.py`) and cost/size settings (`settings.py`) |
| `data_getter/` | Download (`getter.py` for Binance, `yahoo_getter.py`) and `cleaner.py`: raw → processed |
| `data/` | **Code**, not data: `loader.py` loads Parquets; `processor.py` computes features (delta, CVD, CVD wicks, swings, 5-minute trend, NY time, …) |
| `engine/` | The loop (`engine.py`), signal → order (`orders.py`), order → fill (`execution.py`), position and trade log (`position.py`) |
| `strategy/` | The contract (`base.py`) and the example strategies |
| `analytics/` | Metrics (`metrics.py`) and charts (`visualisation.py`) |
| `raw/`, `processed/`, `results/` | Local only, not in git |

## Writing your own strategy

A strategy subclasses `Strategy` from [strategy/base.py](strategy/base.py). The contract has
two parts:

- `required_columns`: the bar columns it reads.
- `generate_signal(bar, position) -> Signal`: called after **every** finished bar. It answers
  "where do I want to be now?" with `Signal(target, stop=None, reward_risk=None)`. The target is
  `LONG`, `FLAT` or `SHORT`, and the engine turns the difference into an order filled at the
  next bar's open.

A minimal example. Save it as `my_strategy.py` in the project root and run
`python my_strategy.py`. It needs the BTCUSDT 2026-07 data from the quickstart.

```python
import pandas as pd

from config.settings import Settings
from data.loader import load_bars
from data.processor import add_delta
from engine.engine import run_backtest
from strategy.base import FLAT, LONG, Signal, Strategy


class BuyingPressure(Strategy):
    """Toy example: long while aggressive buyers dominate the minute, flat otherwise."""
    required_columns = ["delta"]

    def generate_signal(self, bar, position) -> Signal:
        return Signal(LONG if bar.delta > 0 else FLAT)


bars = add_delta(load_bars("BTCUSDT", [(2026, 7)]))
position = run_backtest(bars, BuyingPressure(), Settings())

trades = pd.DataFrame(position.trades)
print(len(trades), "trades, net", round(trades["net_pnl"].sum(), 2), "USD")
```

It makes about 10,000 trades in July 2026 and loses over a million USD net. Almost all of that
is fees: 0.1 % per side on 1 BTC. That is the point of the example. On 1-minute bars, costs
decide everything.

Rules worth knowing:

- **Treat `position` as read-only.** `position.qty == 0` means flat, for example after the
  engine closed the trade at its stop or target.
- **Go `FLAT` before you reverse.** A direct `LONG → SHORT` raises an error in v0.1.
- **Stops and targets.** `stop` and `reward_risk` come together or not at all, and only count
  on entry. The engine sets the target from the *actual* fill price:
  `fill ± reward_risk × |fill − stop|`.
- **Features.** Compute them as columns before the run, with functions like those in
  [data/processor.py](data/processor.py). Never use `.shift(-1)` or whole-column statistics.
- **One object per run.** Create a new strategy object for every run, because it keeps state.

The trade log (`position.trades`) has these columns:

- `direction`, `qty`, `entry_time`, `entry_price`, `exit_time`, `exit_price`
- `gross_pnl`, `fees`, `net_pnl`
- `exit_reason`: `"stop"`, `"ziel"` (= target) or `"signal"`
- `stop`, `target`, `gross_r`, `net_r`

[analytics/metrics.py](analytics/metrics.py) turns it into tables (`stats_table`,
`account_stats`) and an equity curve.

### Included strategies

- **CVD absorption** ([strategy/CVD.py](strategy/CVD.py), binding rules in German in
  [strategy/CVD_spec.md](strategy/CVD_spec.md)). A trend-continuation strategy on BTCUSDT.
  - The 5-minute trend comes from breaks of structure.
  - At the last swing level of the session, CVD breaks its level but price doesn't
    (absorption).
  - Entry on a fresh 1-minute break in the trend direction.
  - Stop 1 tick beyond the 5-minute candle of the absorption, target 1.3 R.
  - Trades only weekdays, 9:30–16:30 New York time.
- **Mean reversion on AAPL** ([strategy/mean_reg_control.py](strategy/mean_reg_control.py),
  [strategy/mean_reg_extreme.py](strategy/mean_reg_extreme.py)).
  - *control*: fade yesterday's daily candle.
  - *extreme*: the same, but only after an unusually large day.

## Example result

The CVD strategy on BTCUSDT, July + August 2026 (89,280 one-minute bars), with the default
`Settings()`: 1 BTC per trade, 10 ticks slippage, 0.1 % fee per side.

| | gross | net |
|---|---|---|
| Trades | 114 (60 stop, 48 target, 6 session close) | |
| Win rate | 44.7 % | 15.8 % |
| Result | −408.73 USD | −15,639.72 USD (fees 15,230.99) |

Before fees the strategy is close to break-even. The fees turn it into −15.6 % in two months.
This is a research finding, not a bug, and it is documented in
[research_log.md](research_log.md) (German).

## Known limitations (v0.1)

- One position at a time, fixed size (`Settings.qty`). No position sizing, no portfolio.
- No direct reversal: `LONG → SHORT` raises `ValueError`. Go `FLAT` first.
- If the entry bar already opens beyond the stop, the run stops with `ValueError`.
- A position still open at the end of the data is not in the trade log or the final balance.
- Equity is booked only when a trade closes. Drawdown *during* an open trade is not visible
  (fine for intraday, wrong for multi-day holds).
- The 5-minute features (`resample_5m`) require complete minutes. Symbols with minutes without
  trades make it raise an error.
- Binance data before 2025 is rejected (millisecond timestamps).
- Costs and P&L are in USD. Shorts have no borrow cost.
- No test suite in the repository yet.

## Roadmap

- Out-of-sample testing and walk-forward optimization
- Monte Carlo (bootstrap, block bootstrap, GBM, reshuffle)
- Tests and CI
- Later: futures (NQ/ES) via Databento

## License

[MIT](LICENSE) © 2026 Julian Mehta
