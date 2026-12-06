"""Local browser UI for the Dhan NIFTY options research backtester."""
from pathlib import Path
import os

import streamlit as st
from dotenv import load_dotenv

from nifty_options_backtest import backtest, download

BASE = Path(__file__).resolve().parent
DATA = BASE / "data" / "nifty_rolling.csv"
TRADES = BASE / "trades.csv"

# Streamlit Community Cloud credentials come from App Settings > Secrets.
# Local runs can use the ignored .env file beside this script.
try:
    dhan_token = st.secrets.get("DHAN_ACCESS_TOKEN", "")
except Exception:
    dhan_token = ""
if dhan_token:
    os.environ["DHAN_ACCESS_TOKEN"] = str(dhan_token)
else:
    load_dotenv(BASE / ".env", override=False)

st.set_page_config(page_title="NIFTY Options Backtest", page_icon="📈", layout="wide")
st.title("NIFTY Options Backtest")
st.caption("Local research tool • Dhan Data API • No orders are placed")
st.warning(
    "Dhan expired option history is ATM-relative and can roll strikes as spot moves. "
    "Treat results as exploratory, not verified fixed-contract performance."
)

with st.sidebar:
    st.header("Historical data")
    start = st.date_input("Start date")
    end = st.date_input("End date (exclusive)")
    interval = st.selectbox("Candle interval", [1, 5, 15, 25, 60], index=1)
    expiry = st.selectbox("Expiry type", ["WEEK", "MONTH"])
    expiry_code = st.selectbox("Expiry selection", [1, 2, 3], format_func=lambda n: {1: "Near", 2: "Next", 3: "Far"}[n])
    strike = st.text_input("Strike relative to ATM", "ATM")
    fetch = st.button("Download Dhan data", type="primary", use_container_width=True)

    st.header("Strategy parameters")
    opening_minutes = st.number_input("Opening range (minutes)", 5, 120, 30, 5)
    stop_pct = st.number_input("Option stop (%)", 1.0, 90.0, 25.0, 1.0) / 100
    target_pct = st.number_input("Option target (%)", 1.0, 200.0, 40.0, 1.0) / 100
    cost_pct = st.number_input("Estimated one-side costs (%)", 0.0, 5.0, 0.2, 0.05) / 100
    force_exit = st.text_input("Time exit (HH:MM)", "15:15")

if fetch:
    if start >= end:
        st.error("End date must be after start date.")
    else:
        try:
            with st.spinner("Requesting historical call and put data from Dhan…"):
                path = download(start.isoformat(), end.isoformat(), DATA, interval,
                                expiry, expiry_code, strike.strip().upper())
            st.success(f"Data saved locally: {path.name}")
        except Exception as exc:
            st.error(f"Data download failed: {exc}")

st.subheader("Run backtest")
if DATA.exists():
    st.caption(f"Using cached data: {DATA.name} ({DATA.stat().st_size / 1024:.1f} KB)")
    run = st.button("Run opening-range backtest", use_container_width=True)
    if run:
        try:
            trades, metrics = backtest(DATA, TRADES, int(opening_minutes), stop_pct,
                                       target_pct, force_exit, cost_pct)
            cols = st.columns(5)
            labels = [("Trades", "trades"), ("Win rate", "win_rate_pct"),
                      ("Total return", "total_return_pct"), ("Max drawdown", "max_drawdown_pct"),
                      ("Average trade", "avg_trade_pct")]
            for col, (label, key) in zip(cols, labels):
                value = metrics[key]
                col.metric(label, f"{value:.2f}" + ("" if key == "trades" else "%"))
            st.dataframe(trades, use_container_width=True, hide_index=True)
            st.download_button("Download trades CSV", TRADES.read_bytes(),
                               file_name="trades.csv", mime="text/csv")
        except Exception as exc:
            st.error(f"Backtest failed: {exc}")
else:
    st.info("Choose a date range and click **Download Dhan data** first.")

st.caption("Long options only. Fees and slippage are rough user-set estimates. Historical results do not predict future returns.")
