"""Run against a local QuantLab backend: uvicorn app.main:app --port 8000."""

from quantlab_sdk import QuantLabClient

client = QuantLabClient("http://127.0.0.1:8000")

health = client.health()
print(f"API status: {health['status']}")
print(f"Dataset: {health['dataset']['label']} (synthetic={health['dataset']['is_synthetic']})")

prices = client.prices("QLX-ALPHA", start="2020-01-01", end="2024-12-31")
metrics = prices["summary"]
print(f"Total return {metrics['total_return']:.2%}; Sharpe {metrics['sharpe_ratio']:.3f}")

result = client.backtest("QLX-ALPHA", strategy="ma_crossover", fast_window=20, slow_window=100, cost_bps=10)
print(f"Backtest Sharpe {result['metrics']['sharpe_ratio']:.3f}; max drawdown {result['metrics']['max_drawdown']:.2%}")

option = client.option(spot=100, strike=100, time_years=1, rate=0.04, volatility=0.2)
print(f"Black-Scholes call {option['price']:.4f}; delta {option['greeks']['delta']:.4f}")
