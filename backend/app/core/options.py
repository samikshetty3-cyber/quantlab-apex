"""Black-Scholes European option pricing and Greeks (educational, hypothetical).

Assumptions: European exercise, no early exercise, constant risk-free rate,
constant dividend yield, constant volatility, continuous trading, no transaction
costs, no jumps, and lognormal terminal prices. Real markets violate every one of
these assumptions. This module is not an execution or market-making engine.
"""

from __future__ import annotations

import math

from scipy.stats import norm

from .errors import DataError


def _d1_d2(spot: float, strike: float, time: float, rate: float, vol: float, dividend: float) -> tuple[float, float]:
    d1 = (math.log(spot / strike) + (rate - dividend + 0.5 * vol**2) * time) / (vol * math.sqrt(time))
    return d1, d1 - vol * math.sqrt(time)


def price(
    *,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    volatility: float,
    dividend_yield: float = 0.0,
    option_type: str = "call",
) -> dict:
    if spot <= 0 or strike <= 0 or time_years <= 0 or volatility <= 0:
        raise DataError("spot, strike, time_years, and volatility must be strictly positive.")
    if option_type not in {"call", "put"}:
        raise DataError("option_type must be 'call' or 'put'.")
    d1, d2 = _d1_d2(spot, strike, time_years, rate, volatility, dividend_yield)
    discount_r = math.exp(-rate * time_years)
    discount_q = math.exp(-dividend_yield * time_years)
    call_value = spot * discount_q * norm.cdf(d1) - strike * discount_r * norm.cdf(d2)
    put_value = strike * discount_r * norm.cdf(-d2) - spot * discount_q * norm.cdf(-d1)
    if option_type == "call":
        value = call_value
        delta = discount_q * norm.cdf(d1)
        theta = (
            -spot * discount_q * norm.pdf(d1) * volatility / (2 * math.sqrt(time_years))
            - rate * strike * discount_r * norm.cdf(d2)
            + dividend_yield * spot * discount_q * norm.cdf(d1)
        )
        rho = strike * time_years * discount_r * norm.cdf(d2)
    else:
        value = put_value
        delta = -discount_q * norm.cdf(-d1)
        theta = (
            -spot * discount_q * norm.pdf(d1) * volatility / (2 * math.sqrt(time_years))
            + rate * strike * discount_r * norm.cdf(-d2)
            - dividend_yield * spot * discount_q * norm.cdf(-d1)
        )
        rho = -strike * time_years * discount_r * norm.cdf(-d2)
    gamma = discount_q * norm.pdf(d1) / (spot * volatility * math.sqrt(time_years))
    vega = spot * discount_q * norm.pdf(d1) * math.sqrt(time_years)
    parity_rhs = spot * discount_q - strike * discount_r
    parity_lhs = call_value - put_value
    return {
        "inputs": {
            "spot": spot,
            "strike": strike,
            "time_years": time_years,
            "rate": rate,
            "volatility": volatility,
            "dividend_yield": dividend_yield,
            "option_type": option_type,
        },
        "price": float(value),
        "d1": float(d1),
        "d2": float(d2),
        "discount_factor_rate": discount_r,
        "discount_factor_dividend": discount_q,
        "greeks": {
            "delta": float(delta),
            "gamma": float(gamma),
            "vega_per_1_00_vol": float(vega),
            "vega_per_1_percentage_point": float(vega / 100.0),
            "theta_per_year": float(theta),
            "theta_per_calendar_day": float(theta / 365.0),
            "rho_per_1_00_rate": float(rho),
            "rho_per_1_percentage_point": float(rho / 100.0),
        },
        "put_call_parity": {
            "call_value": float(call_value),
            "put_value": float(put_value),
            "call_minus_put": float(parity_lhs),
            "spot_discounted_minus_strike_discounted": float(parity_rhs),
            "difference": float(parity_lhs - parity_rhs),
        },
        "assumptions": [
            "European exercise only; American early exercise is not modeled.",
            "Constant volatility, rate, and dividend yield over the option's life.",
            "Lognormal terminal price with no jumps, stochastic volatility, or fat tails.",
            "Continuous trading, no transaction costs, taxes, or liquidity constraints.",
            "Hypothetical educational valuation, not a quote or investment recommendation.",
        ],
    }


def implied_volatility(
    *,
    target_price: float,
    spot: float,
    strike: float,
    time_years: float,
    rate: float,
    dividend_yield: float = 0.0,
    option_type: str = "call",
    tolerance: float = 1e-8,
    max_iterations: int = 200,
) -> dict:
    """Bisection implied volatility on (1e-6, 5.0), with no arbitrage-bound check."""
    discount_r = math.exp(-rate * time_years)
    discount_q = math.exp(-dividend_yield * time_years)
    if option_type == "call":
        lower_bound = max(0.0, spot * discount_q - strike * discount_r)
    else:
        lower_bound = max(0.0, strike * discount_r - spot * discount_q)
    if target_price < lower_bound:
        raise DataError(
            f"Target price {target_price:.6f} is below the no-arbitrage lower bound {lower_bound:.6f}."
        )
    low, high = 1e-6, 5.0
    high_price = price(
        spot=spot, strike=strike, time_years=time_years, rate=rate,
        volatility=high, dividend_yield=dividend_yield, option_type=option_type,
    )["price"]
    if target_price > high_price:
        raise DataError("Target price exceeds the 500% volatility valuation; no solution in range.")
    mid = 0.5 * (low + high)
    for iteration in range(max_iterations):
        mid = 0.5 * (low + high)
        valuation = price(
            spot=spot, strike=strike, time_years=time_years, rate=rate,
            volatility=mid, dividend_yield=dividend_yield, option_type=option_type,
        )["price"]
        if abs(valuation - target_price) < tolerance:
            break
        if valuation < target_price:
            low = mid
        else:
            high = mid
    return {
        "implied_volatility": float(mid),
        "target_price": float(target_price),
        "repriced_value": float(
            price(
                spot=spot, strike=strike, time_years=time_years, rate=rate,
                volatility=mid, dividend_yield=dividend_yield, option_type=option_type,
            )["price"]
        ),
        "iterations": iteration + 1,
        "tolerance": tolerance,
        "note": "Implied volatility is a model-implied number under Black-Scholes assumptions, not a forecast.",
    }
