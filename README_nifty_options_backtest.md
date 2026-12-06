# NIFTY options backtest (Dhan Data API)

This is a research scaffold, not a promise of profit or an automated trading bot. It downloads the Dhan rolling/expired options chart data for NIFTY (underlying security ID `13`) and runs a simple, falsifiable baseline: 30-minute spot opening-range breakout, long ATM call on an upside break or ATM put on a downside break, 25% premium stop, 40% premium target, and time exit at 15:15. It takes at most one trade per day. Fees/slippage are an editable rough two-sided percentage estimate, not a broker charge calculator.

## Critical data limitation

Dhan's expired-options endpoint supplies strike selections relative to ATM (`ATM`, `ATM+1`, etc.). As spot moves, a relative series can represent different absolute strikes. Therefore the baseline's option OHLC path may not equal a continuously held fixed contract. Results are exploratory and should not be used to claim tradable performance. For decision-grade testing, use a fixed-contract historical dataset or capture and archive actual contract candles, then resolve entries to the exact listed expiry/strike and model fills, lot sizing, brokerage, exchange charges, taxes, and slippage.

The API's rolling expired data is documented for up to five years and bounded date windows; this downloader requests consecutive 30-day windows. The active-contract intraday endpoint is separate and does not substitute for expired contract history.

## Setup

Python 3.10+ is recommended.

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

Open the `.env` file beside `nifty_options_backtest.py` and add your token:

```text
DHAN_ACCESS_TOKEN=paste_your_Dhan_access_token_here
```

Save the file. The downloader loads it automatically, including when you launch the script from another working directory. `.env` is excluded by `.gitignore`; keep the token out of scripts, CSV files, screenshots, and chat. Reissue it if exposed.

## Use the browser interface on localhost

In PowerShell, change to the folder containing `app.py`, then install dependencies and start the local web app. You do not need to activate the virtual environment or open Visual Studio:

```powershell
cd "C:\path\to\outputs"
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
.\.venv\Scripts\python.exe -m streamlit run .\app.py
```

Open `http://localhost:8501` in your browser. Keep the PowerShell window open while using it; press `Ctrl+C` there to stop the local app. The app reads `.env` from its own folder through the downloader.

## Download data

```powershell
python nifty_options_backtest.py download --start 2025-01-01 --end 2025-02-01 --interval 5 --expiry WEEK --expiry-code 1 --strike ATM --out data/nifty_rolling.csv
```

`--end` is exclusive. `expiry-code` is near/next/far (`1/2/3`). Calls and puts are requested separately. The API determines the rolling expiry/strike according to its selection rules.

## Run baseline

```powershell
python nifty_options_backtest.py backtest --csv data/nifty_rolling.csv --out outputs/trades.csv
```

Tune only on a training period, then report untouched out-of-sample periods. Compare the baseline against no-trade and buy-and-hold-like benchmarks; examine trade count, expectancy, drawdown, and stability by year/regime. A strategy should be rejected if returns disappear after realistic costs or small parameter changes. Avoid selecting settings solely by the best historical return.

## Strategy assessment

No strategy can be identified as “best” or guaranteed profitable without validated data and out-of-sample results. Opening-range breakout is included as a transparent starting hypothesis because it produces rule-based entries and fixed risk exits that can be inspected. Compare it later with alternatives (for example, trend pullback or volatility-filtered breakout) using the same dataset and cost assumptions. Options are leveraged; long premium can lose 100% of premium, and short options can lose much more. This scaffold only buys options and does not place orders.
