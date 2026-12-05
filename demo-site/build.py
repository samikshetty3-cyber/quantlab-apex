"""Render the public demo from the same synthetic statistics as the demo API."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from demo_app import SUMMARY

data = SUMMARY
values = [point["value"] for point in data["series"]]
low, high = min(values), max(values)
points = " ".join(
    f"{12 + 696 * i / (len(values) - 1):.2f},{222 - 210 * (value - low) / (high - low):.2f}"
    for i, value in enumerate(values)
)
destination = Path(sys.argv[1])
destination.mkdir(parents=True, exist_ok=True)
html = Path(__file__).with_name("template.html").read_text(encoding="utf-8")
for marker, value in {
    "OBSERVATIONS": f"{data['observations']:,}",
    "VOLATILITY": f"{data['annualized_volatility']:.2%}",
    "DRAWDOWN": f"{data['max_drawdown']:.2%}",
    "POINTS": points,
    "START": data["series"][0]["date"],
    "END": data["series"][-1]["date"],
}.items():
    html = html.replace(f"[[{marker}]]", value)
(destination / "index.html").write_text(html, encoding="utf-8")
