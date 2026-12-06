"""Research-only NIFTY options backtester using Dhan's rolling options API.

No order placement is implemented. Rolling ATM-relative contract data is not a
fixed-strike tradable series; results must be treated as exploratory.
"""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from typing import Any

import pandas as pd
import requests
from dotenv import load_dotenv

API = "https://api.dhan.co/v2/charts/rollingoption"
# Use Dhan's documented example fields. The strategy consumes OHLC and spot;
# volume and OI are retained to match the API's published request example.
FIELDS = ["open", "high", "low", "close", "volume", "oi", "spot"]


def _series_to_frame(series: dict[str, Any], option: str) -> pd.DataFrame:
    """Unpack Dhan's column-oriented chart response into timestamp rows."""
    if not isinstance(series, dict) or not series.get("timestamp"):
        return pd.DataFrame()
    n = len(series["timestamp"])
    data = {k: v for k, v in series.items() if isinstance(v, list) and len(v) == n}
    df = pd.DataFrame(data)
    # Dhan timestamps are epoch seconds; handle ISO strings too.
    if pd.api.types.is_numeric_dtype(df["timestamp"]):
        df["timestamp"] = pd.to_datetime(df["timestamp"], unit="s", utc=True).dt.tz_convert("Asia/Kolkata").dt.tz_localize(None)
    else:
        df["timestamp"] = pd.to_datetime(df["timestamp"])
    df["option"] = option
    return df.sort_values("timestamp").drop_duplicates("timestamp")


def fetch_rolling(session: requests.Session, token: str, start: str, end: str,
                  option: str, interval: int, expiry_flag: str,
                  expiry_code: int, strike: str) -> pd.DataFrame:
    payload = {
        # Dhan's official Python SDK README uses INDEX for this endpoint's
        # NIFTY underlying (securityId 13); some API references label it OPTIDX.
        "securityId": 13, "exchangeSegment": "NSE_FNO", "instrument": "INDEX",
        "expiryFlag": expiry_flag, "expiryCode": expiry_code, "strike": strike,
        "drvOptionType": option, "requiredData": FIELDS,
        # The endpoint schema declares interval as one of the string enums.
        "fromDate": start, "toDate": end, "interval": str(interval),
    }
    response = session.post(API, json=payload, headers={"access-token": token,
        "Content-Type": "application/json", "Accept": "application/json"}, timeout=45)
    try:
        body = response.json()
    except ValueError:
        body = {"response": response.text[:2000]}
    if not response.ok:
        # Dhan puts the actionable validation reason in the 400 response body.
        detail = body.get("errorMessage") or body.get("remarks") or body.get("response") or str(body)
        code = body.get("errorCode")
        prefix = f"Dhan API returned HTTP {response.status_code}"
        if code:
            prefix += f" ({code})"
        request_summary = {k: v for k, v in payload.items()}
        raise RuntimeError(f"{prefix}: {detail}. Request parameters: {request_summary}")
    if body.get("status") == "failure":
        raise RuntimeError(body.get("remarks") or body)
    data = body.get("data", {})
    # SDK and API revisions have returned either ce/pe or a direct series.
    key = "ce" if option == "CALL" else "pe"
    series = data.get(key, data) if isinstance(data, dict) else {}
    return _series_to_frame(series, option)


def download(start: str, end: str, out: Path, interval: int = 5,
             expiry_flag: str = "WEEK", expiry_code: int = 1,
             strike: str = "ATM") -> Path:
    # Load the project-local .env so the script works from any current directory.
    load_dotenv(Path(__file__).with_name(".env"), override=False)
    token = os.environ.get("DHAN_ACCESS_TOKEN")
    if not token:
        raise SystemExit("Set DHAN_ACCESS_TOKEN in your environment first.")
    session = requests.Session()
    chunks: list[pd.DataFrame] = []
    # API range is limited; request consecutive 30-day chunks, end-exclusive.
    cursor = pd.Timestamp(start)
    finish = pd.Timestamp(end)
    while cursor < finish:
        stop = min(cursor + pd.Timedelta(days=30), finish)
        for option in ("CALL", "PUT"):
            frame = fetch_rolling(session, token, cursor.strftime("%Y-%m-%d"),
                                  stop.strftime("%Y-%m-%d"), option, interval,
                                  expiry_flag, expiry_code, strike)
            if not frame.empty:
                chunks.append(frame)
            time.sleep(0.35)
        cursor = stop
    if not chunks:
        raise RuntimeError("Dhan returned no candles for this range/selection.")
    out.parent.mkdir(parents=True, exist_ok=True)
    result = pd.concat(chunks, ignore_index=True).sort_values(["timestamp", "option"])
    result.drop_duplicates(["timestamp", "option"], keep="last").to_csv(out, index=False)
    return out


def backtest(csv_path: Path, out: Path, opening_minutes: int = 30,
             stop_pct: float = 0.25, target_pct: float = 0.40,
             force_exit: str = "15:15", cost_pct: float = 0.002) -> tuple[pd.DataFrame, dict[str, float]]:
    """Opening-range breakout; buy ATM option on next bar, one trade/day.

    Signal is computed from spot. Entry/exit use option OHLC. For conservative
    intrabar ambiguity, stop is assumed hit before target when both touched.
    """
    df = pd.read_csv(csv_path, parse_dates=["timestamp"])
    required = {"timestamp", "option", "open", "high", "low", "close", "spot"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"CSV missing columns: {', '.join(sorted(missing))}")
    df = df.dropna(subset=["timestamp", "option", "open", "high", "low", "close", "spot"])
    df["day"] = df.timestamp.dt.date
    trades = []
    for day, daydf in df.groupby("day", sort=True):
        daydf = daydf.sort_values("timestamp")
        first = daydf.timestamp.min()
        opening_end = first + pd.Timedelta(minutes=opening_minutes)
        spot_bars = daydf.drop_duplicates("timestamp").set_index("timestamp").sort_index()
        opening = spot_bars[spot_bars.timestamp.le(opening_end)] if "timestamp" in spot_bars else spot_bars.loc[:opening_end]
        if len(opening) < 2:
            continue
        hi, lo = opening.spot.max(), opening.spot.min()
        # Scan only bars after range formation. First breakout determines side.
        after = spot_bars.loc[spot_bars.index > opening_end]
        signal = None
        for ts, row in after.iterrows():
            if row.spot > hi:
                signal = (ts, "CALL")
                break
            if row.spot < lo:
                signal = (ts, "PUT")
                break
        if signal is None:
            continue
        signal_ts, side = signal
        opt = daydf[(daydf.option.str.upper() == side) & (daydf.timestamp >= signal_ts)].sort_values("timestamp")
        if len(opt) < 2:
            continue
        entry = opt.iloc[0]
        entry_price = float(entry.open)
        if entry_price <= 0:
            continue
        stop, target = entry_price * (1 - stop_pct), entry_price * (1 + target_pct)
        exit_price, reason, exit_ts = float(opt.iloc[-1].close), "EOD", opt.iloc[-1].timestamp
        for bar in opt.iloc[1:].itertuples():
            if bar.timestamp.strftime("%H:%M") >= force_exit:
                exit_price, reason, exit_ts = float(bar.close), "TIME", bar.timestamp
                break
            if float(bar.low) <= stop:
                exit_price, reason, exit_ts = stop, "STOP", bar.timestamp
                break
            if float(bar.high) >= target:
                exit_price, reason, exit_ts = target, "TARGET", bar.timestamp
                break
        gross = exit_price / entry_price - 1
        net = gross - 2 * cost_pct
        trades.append({"date": str(day), "side": side, "signal_time": signal_ts,
            "entry_time": entry.timestamp, "exit_time": exit_ts,
            "entry": entry_price, "exit": exit_price, "reason": reason,
            "gross_return_pct": gross * 100, "net_return_pct": net * 100})
    result = pd.DataFrame(trades)
    out.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(out, index=False)
    returns = result.net_return_pct / 100 if not result.empty else pd.Series(dtype=float)
    equity = (1 + returns).cumprod() if not returns.empty else pd.Series(dtype=float)
    summary = {
        "trades": float(len(result)),
        "win_rate_pct": float((returns > 0).mean() * 100) if len(returns) else 0.0,
        "total_return_pct": float((equity.iloc[-1] - 1) * 100) if len(equity) else 0.0,
        "max_drawdown_pct": float(((equity / equity.cummax()) - 1).min() * 100) if len(equity) else 0.0,
        "avg_trade_pct": float(returns.mean() * 100) if len(returns) else 0.0,
    }
    return result, summary


def main() -> None:
    p = argparse.ArgumentParser(description="Research-only Dhan NIFTY options backtester")
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download", help="Fetch rolling expired NIFTY option candles")
    d.add_argument("--start", required=True, help="YYYY-MM-DD")
    d.add_argument("--end", required=True, help="YYYY-MM-DD, exclusive")
    d.add_argument("--out", type=Path, default=Path("data/nifty_rolling.csv"))
    d.add_argument("--interval", type=int, default=5, choices=[1, 5, 15, 25, 60])
    d.add_argument("--expiry", choices=["WEEK", "MONTH"], default="WEEK")
    d.add_argument("--expiry-code", type=int, choices=[1, 2, 3], default=1)
    d.add_argument("--strike", default="ATM", help="ATM, ATM+1, ATM-1, etc.")
    b = sub.add_parser("backtest", help="Run opening-range breakout on downloaded CSV")
    b.add_argument("--csv", type=Path, required=True)
    b.add_argument("--out", type=Path, default=Path("outputs/trades.csv"))
    b.add_argument("--opening-minutes", type=int, default=30)
    b.add_argument("--stop-pct", type=float, default=0.25, help="fraction, e.g. 0.25 = 25%")
    b.add_argument("--target-pct", type=float, default=0.40)
    b.add_argument("--cost-pct", type=float, default=0.002, help="one-side percentage cost estimate")
    b.add_argument("--force-exit", default="15:15")
    a = p.parse_args()
    if a.cmd == "download":
        print(download(a.start, a.end, a.out, a.interval, a.expiry, a.expiry_code, a.strike))
    else:
        trades, metrics = backtest(a.csv, a.out, a.opening_minutes, a.stop_pct,
                                   a.target_pct, a.force_exit, a.cost_pct)
        print(f"Trades saved: {a.out} ({len(trades)})")
        for k, v in metrics.items():
            print(f"{k}: {v:.2f}")


if __name__ == "__main__":
    main()
