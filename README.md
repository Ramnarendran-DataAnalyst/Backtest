# NIFTY Options Backtester (Dhan + Streamlit)

Research-only NIFTY options backtesting app using Dhan's Data API. It downloads Dhan rolling/expired options candles and tests a 30-minute spot opening-range breakout: buy ATM calls on upside breaks, ATM puts on downside breaks, then use a premium stop, target, and time exit. The app does not place orders.

## Data limitation

Dhan expired options data is selected relative to ATM. As NIFTY moves, a relative selection can refer to a different absolute strike. Backtest option candles may therefore not represent continuously holding one fixed listed contract. Treat results as exploratory. Validate using fixed-contract historical data and realistic fills, expiry, lot sizing, brokerage, taxes, and slippage before drawing conclusions.

## Run locally

Python 3.10+ is recommended. From this repository folder:

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\requirements.txt
```

Create `.env` in this folder (it is ignored by Git) with:

```text
DHAN_ACCESS_TOKEN=your_Dhan_access_token
```

Start the local browser app:

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\app.py
```

Open `http://localhost:8501`. Keep the terminal open while using it; press `Ctrl+C` to stop the app.

## Deploy from GitHub to Streamlit Community Cloud

1. Create a GitHub repository and upload the contents of this folder to the repository root. Include `app.py`, `nifty_options_backtest.py`, `requirements.txt`, `.gitignore`, and this README. Do not commit `.env`, `.venv`, downloaded data, or trade output.
2. In Streamlit Community Cloud, choose **Create app**, select the repository and branch, and set the app file path to `app.py`.
3. In the app's **Settings → Secrets**, add the token in TOML form:

   ```toml
   DHAN_ACCESS_TOKEN = "your_Dhan_access_token"
   ```

4. Deploy. The hosted app reads the token from Streamlit Secrets; local runs read it from `.env`.

Never put the token in source code, a committed file, a screenshot, or a public issue. If it is exposed, revoke/rotate it through Dhan.

## Included strategy and risk

The opening-range breakout is a transparent hypothesis to evaluate, not a known profitable or “best” strategy. Tune on a training period and report untouched out-of-sample results. Long options can lose the full premium. Fees/slippage in this starter are rough user inputs, not a full Indian contract-note charge model.

## CLI alternative

```powershell
.\.venv\Scripts\python.exe .\nifty_options_backtest.py download --start 2025-01-01 --end 2025-02-01 --out .\data\nifty_rolling.csv
.\.venv\Scripts\python.exe .\nifty_options_backtest.py backtest --csv .\data\nifty_rolling.csv --out .\trades.csv
```
