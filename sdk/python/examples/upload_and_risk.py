"""Upload a CSV and run risk analytics with the QuantLab SDK.

Usage:
    .venv/bin/python sdk/python/examples/upload_and_risk.py path/to/prices.csv

The CSV must contain `date` and `close` columns (optional OHLCV columns are
accepted). At least 60 valid rows are required.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from quantlab_sdk import QuantLabClient, QuantLabAPIError, QuantLabConnectionError


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit("usage: upload_and_risk.py path/to/prices.csv")
    csv_path = Path(sys.argv[1])
    if not csv_path.exists():
        raise SystemExit(f"file not found: {csv_path}")

    client = QuantLabClient(os.environ.get("QUANTLAB_API_URL", "http://127.0.0.1:8000"))
    try:
        uploaded = client.upload_dataset(csv_path)
        ticker = uploaded["dataset"]["ticker"]
        print(f"Stored as {ticker} ({uploaded['dataset']['observations']} rows)")

        report = client.risk(ticker, confidences=(0.95, 0.99), corr_tickers=["QLX-ALPHA"])
        summary = report["summary"]
        print(
            f"Annualized return : {summary['annualized_return']:.2%}\n"
            f"Annualized vol    : {summary['annualized_volatility']:.2%}\n"
            f"Sharpe            : {summary['sharpe_ratio']:.3f}\n"
            f"Max drawdown      : {summary['max_drawdown']:.2%}\n"
            f"VaR 95%           : {report['tail_risk'][0]['var_historical']:.2%}"
        )
    except QuantLabAPIError as exc:
        raise SystemExit(f"API rejected the request ({exc.status}): {exc}") from exc
    except QuantLabConnectionError as exc:
        raise SystemExit(f"QuantLab is not reachable: {exc}") from exc


if __name__ == "__main__":
    main()
