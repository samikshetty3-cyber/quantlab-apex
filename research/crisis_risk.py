#!/usr/bin/env python3
"""Study B — historical drawdowns and hypothetical cascade risk.

Two questions, kept deliberately separate:

1. **Descriptive, real data.** How deep and how long were the drawdowns of the
   Shiller monthly real total-return series, and how do loss
   magnitudes compare with normal-model expectations?
2. **Mechanical, hypothetical networks.** How does a stylised shock translate
   into clearing shortfalls and defaults across network topologies?

The second part is a simulation of model mechanics. It uses no interbank
exposure data and cannot be compared numerically with the historical drawdowns.
Mixing the two would be a category error, so the report presents them as
distinct evidence.

Run:
    .venv/bin/python research/crisis_risk.py
    .venv/bin/python research/crisis_risk.py --check
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core import longrun, network  # noqa: E402

OUT_DIR = ROOT / "research" / "outputs"
JSON_PATH = OUT_DIR / "crisis_risk.json"
MD_PATH = OUT_DIR / "CRISIS_RISK_REPORT.md"
SHOCKS = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0]


def _episodes(frame: pd.DataFrame, limit: int = 8) -> list[dict]:
    """Peak-to-recovery drawdowns on the real total-return index."""
    index = pd.Series(frame["real_total_return_price"].to_numpy(dtype=float), index=pd.DatetimeIndex(frame["date"]))
    index = index / index.iloc[0] * 100.0
    peak = index.cummax()
    drawdown = index / peak - 1.0
    rows: list[dict] = []
    in_episode = False
    peak_date = trough_date = None
    for date, value in drawdown.items():
        if not in_episode and value < -1e-12:
            in_episode = True
            peak_date = index.loc[:date].idxmax()
            trough_date = date
        elif in_episode:
            if value < drawdown.loc[trough_date]:
                trough_date = date
            if value >= -1e-12:
                rows.append(_episode_row(index, peak_date, trough_date, date))
                in_episode = False
    if in_episode:
        rows.append(_episode_row(index, peak_date, trough_date, None))
    # Depth is negative; the deepest episode is the most negative value.
    rows.sort(key=lambda row: row["depth"])
    return rows[:limit]


def _episode_row(index: pd.Series, peak, trough, recovery) -> dict:
    depth = float(index.loc[trough] / index.loc[peak] - 1.0)
    months_to_trough = (trough.year - peak.year) * 12 + (trough.month - peak.month)
    months_to_recover = None if recovery is None else (recovery.year - peak.year) * 12 + (recovery.month - peak.month)
    return {
        "peak": str(peak.date()),
        "trough": str(trough.date()),
        "recovery": None if recovery is None else str(recovery.date()),
        "depth": depth,
        "months_to_trough": int(months_to_trough),
        "months_to_recover": None if months_to_recover is None else int(months_to_recover),
    }


def historical() -> dict:
    frame = longrun.load_series()
    returns = pd.Series(
        np.log(frame["real_total_return_price"].to_numpy(dtype=float)),
        index=pd.DatetimeIndex(frame["date"]),
    ).diff().dropna()
    index = pd.Series(frame["real_total_return_price"].to_numpy(dtype=float), index=pd.DatetimeIndex(frame["date"]))
    index = index / index.iloc[0] * 100.0
    episodes = _episodes(frame)
    worst = float(returns.min())
    monthly_sigma = float(returns.std(ddof=1))
    worst_twelve = float((index / index.shift(12) - 1.0).min())
    normal_worst = -monthly_sigma * float(np.sqrt(2 * math.log(len(returns))))
    share_below_3sigma = float((returns < -3 * monthly_sigma).mean())
    normal_share_3sigma = float(0.0013498980316301)
    return {
        "dataset": "SHILLER-SP500-MONTHLY",
        "role": "real public data",
        "coverage": {"start": str(frame["date"].iloc[0].date()), "end": str(frame["date"].iloc[-1].date()), "months": int(len(frame))},
        "returns": {
            "observations": int(len(returns)),
            "monthly_volatility": monthly_sigma,
            "annualized_volatility": monthly_sigma * math.sqrt(12),
            "worst_month": worst,
            "worst_month_date": str(returns.idxmin().date()),
            "normal_expected_worst_month_approx": normal_worst,
            "share_below_3sigma": share_below_3sigma,
            "normal_share_below_3sigma": normal_share_3sigma,
            "ratio_observed_to_normal_3sigma": share_below_3sigma / normal_share_3sigma,
            "worst_twelve_month_return": worst_twelve,
        },
        "drawdown_episodes": episodes,
        "note": (
            "Monthly closes understate intra-month losses. The normal benchmark is an approximation for a long iid sample, "
            "not a model of equity returns."
        ),
    }


def cascades() -> dict:
    rows = []
    for preset_id, preset in network.PRESETS.items():
        for shock in SHOCKS:
            result = network.simulate(preset=preset_id, shock={"credit": -shock, "equity": -shock})
            rows.append(
                {
                    "preset": preset_id,
                    "label": preset["label"],
                    "asset_class_shock": -shock,
                    "clearing_defaults": result["clearing"]["default_count"],
                    "clearing_shortfall_ratio": result["clearing"]["shortfall_ratio"],
                    "threshold_defaults": result["contagion"]["default_count"],
                    "threshold_rounds": len(result["contagion"]["rounds"]),
                    "aggregate_asset_loss": result["system_metrics"]["aggregate_asset_loss"],
                    "institutions": result["system_metrics"]["institution_count"],
                }
            )
    return {
        "role": "hypothetical simulation",
        "notice": network.HYPOTHETICAL_NOTICE,
        "shocks_tested": [abs(value) for value in [row["asset_class_shock"] for row in rows if row["preset"] == "ring-6"]],
        "rows": rows,
        "summary": [
            {
                "preset": preset_id,
                "label": preset["label"],
                "first_shock_with_clearing_default": min(
                    [abs(row["asset_class_shock"]) for row in rows if row["preset"] == preset_id and row["clearing_defaults"] > 0],
                    default=None,
                ),
                "max_clearing_shortfall_ratio": max(
                    row["clearing_shortfall_ratio"] for row in rows if row["preset"] == preset_id
                ),
                "max_threshold_defaults": max(row["threshold_defaults"] for row in rows if row["preset"] == preset_id),
            }
            for preset_id, preset in network.PRESETS.items()
        ],
    }


def build() -> dict:
    return {
        "study": "B",
        "title": "Historical drawdown risk and hypothetical cascade risk",
        "research_question": (
            "How severe were real multi-decade equity drawdowns, and how do stylised network shocks propagate "
            "through different topologies?"
        ),
        "classification": {
            "historical_component": "descriptive statistics on a locally built public dataset",
            "network_component": "hypothetical, parameter-driven simulation",
            "joint_inference": "none: the two components are not on a common scale and are not combined",
        },
        "historical": historical(),
        "cascades": cascades(),
        "limitations": [
            "The historical series is monthly, CPI-deflated, and revised by its compiler; intra-month drawdowns are invisible.",
            "Drawdown episodes are selected ex post from the same sample used to describe them.",
            "Network presets are illustrative constructions, not estimates of any real institution or market.",
            "No interbank exposure data is public at the required granularity, so the cascade results cannot be calibrated.",
            "The clearing model assumes pro-rata recovery and no fire sales, funding runs, or policy intervention.",
        ],
        "reproduce": ".venv/bin/python research/crisis_risk.py",
    }


def render(payload: dict) -> str:
    hist = payload["historical"]
    returns = hist["returns"]
    casc = payload["cascades"]
    lines = [
        "# Study B — Historical drawdowns and hypothetical cascade risk",
        "",
        "**Classification.** The first half is descriptive statistics on a real public dataset. The second half is a",
        "hypothetical simulation of network mechanics. They are not combined into a single risk number.",
        "",
        "## Research question",
        "",
        payload["research_question"],
        "",
        "## Part 1 — Real drawdowns (Shiller monthly real total returns)",
        "",
        f"Coverage: {hist['coverage']['start']} to {hist['coverage']['end']} ({hist['coverage']['months']:,} months).",
        "",
        "| Statistic | Value |",
        "| --- | --- |",
        f"| Annualized volatility | {returns['annualized_volatility']:.2%} |",
        f"| Worst month | {returns['worst_month']:.2%} ({returns['worst_month_date']}) |",
        f"| Worst rolling 12 months | {returns['worst_twelve_month_return']:.2%} |",
        f"| Share of months below −3σ | {returns['share_below_3sigma']:.3%} |",
        f"| Normal-model share below −3σ | {returns['normal_share_below_3sigma']:.3%} |",
        f"| Observed / normal tail frequency | {returns['ratio_observed_to_normal_3sigma']:.1f}× |",
        "",
        "### Deepest peak-to-recovery episodes",
        "",
        "| Peak | Trough | Recovery | Depth | Months to trough | Months to recover |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row in hist["drawdown_episodes"]:
        lines.append(
            f"| {row['peak']} | {row['trough']} | {row['recovery'] or 'open'} | {row['depth']:.1%} | "
            f"{row['months_to_trough']} | {row['months_to_recover'] if row['months_to_recover'] is not None else '—'} |"
        )
    lines += [
        "",
        "The tail-frequency comparison is the substantive point: a normal model with the same volatility produces",
        f"roughly one month in 741 beyond −3σ, while this sample has {returns['ratio_observed_to_normal_3sigma']:.1f} times as many.",
        "That is why normal-based VaR understates long-horizon equity risk.",
        "",
        "## Part 2 — Hypothetical cascade mechanics",
        "",
        f"> {casc['notice']}",
        "",
        "A simultaneous credit and equity shock of the stated size is applied to every institution's external assets",
        "through its declared asset-class weights. Loss-given-default is 60%.",
        "",
        "| Topology | Institutions | First shock with a clearing default | Max clearing shortfall | Max threshold defaults |",
        "| --- | --- | --- | --- | --- |",
    ]
    institutions = {row["preset"]: row["institutions"] for row in casc["rows"]}
    for row in casc["summary"]:
        first = f"{row['first_shock_with_clearing_default']:.0%}" if row["first_shock_with_clearing_default"] is not None else "none up to 100%"
        lines.append(
            f"| {row['label']} | {institutions[row['preset']]} | {first} | {row['max_clearing_shortfall_ratio']:.2%} | "
            f"{row['max_threshold_defaults']} |"
        )
    lines += [
        "",
        "### Reading the comparison",
        "",
        "- Topologies differ in size, capital, and total exposure, so the ranking is not a controlled experiment about structure alone.",
        "- The ring can absorb large shocks because circular payments finance each other; this is a property of the clearing model, not evidence that rings are safe.",
        "- The chain propagates failures furthest because every node depends on a single upstream payment.",
        "- The threshold model is more pessimistic than clearing by construction: it ignores incoming payments.",
        "",
        "## Why the two parts are not combined",
        "",
        "The historical drawdown is an observed outcome of a real market over 150 years. The cascade shortfall is a",
        "mechanical output of parameters chosen by the analyst. There is no defensible mapping from one to the other,",
        "and no calibration data exists in this repository. Any statement such as \"a 40% equity shock would cause a",
        "3.9% payment shortfall in the banking system\" would be fabricated.",
        "",
        "## Limitations",
        "",
    ]
    lines += [f"- {item}" for item in payload["limitations"]]
    lines += [
        "",
        "## Reproduce",
        "",
        "```bash",
        payload["reproduce"],
        "```",
        "",
        "Deterministic: fixed public snapshot, fixed shock grid, no random seed.",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="verify the stored outputs match a fresh run")
    args = parser.parse_args()
    payload = build()
    rendered = render(payload)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(payload, indent=2, sort_keys=True) + "\n"
    if args.check:
        ok = True
        for path, expected in ((JSON_PATH, serialized), (MD_PATH, rendered)):
            if not path.exists():
                print(f"missing {path}")
                ok = False
            elif path.read_text(encoding="utf-8") != expected:
                print(f"out of date: {path}")
                ok = False
        print("outputs match" if ok else "outputs differ; re-run without --check")
        return 0 if ok else 1
    JSON_PATH.write_text(serialized, encoding="utf-8")
    MD_PATH.write_text(rendered, encoding="utf-8")
    print(f"wrote {JSON_PATH.relative_to(ROOT)} and {MD_PATH.relative_to(ROOT)}")
    print(f"episodes={len(payload['historical']['drawdown_episodes'])} cascade_rows={len(payload['cascades']['rows'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
