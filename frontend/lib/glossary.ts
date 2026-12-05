export interface GlossaryEntry {
  term: string;
  short: string;
  detail: string;
}

/** Shared quantitative definitions used by metric tooltips and the Academy. */
export const GLOSSARY: GlossaryEntry[] = [
  {
    term: "Sharpe ratio",
    short: "(annualized excess return) / annualized volatility.",
    detail:
      "Computed from daily excess returns over the risk-free rate, using sample standard deviation and √252 annualization. It assumes volatility is the right measure of risk and is not a forecast.",
  },
  {
    term: "Sortino ratio",
    short: "Excess return divided by downside deviation.",
    detail:
      "Like Sharpe, but penalizes only shortfalls below the minimum acceptable return (the risk-free rate here) rather than all volatility.",
  },
  {
    term: "Calmar ratio",
    short: "Annualized return / maximum drawdown.",
    detail:
      "A drawdown-adjusted return measure. It is unstable when maximum drawdown is small and ignores the frequency of drawdowns.",
  },
  {
    term: "Maximum drawdown",
    short: "Largest peak-to-trough decline in equity.",
    detail:
      "Reported as a positive magnitude. The paired peak, trough, recovery, and duration describe one historical episode, not a worst-case bound.",
  },
  {
    term: "Value at Risk",
    short: "Loss threshold not exceeded with a stated confidence.",
    detail:
      "Historical VaR is an empirical quantile. Parametric VaR assumes normal iid returns. Neither describes the size of losses beyond the threshold; CVaR does.",
  },
  {
    term: "CVaR / Expected Shortfall",
    short: "Average loss conditional on exceeding VaR.",
    detail:
      "The mean of losses at or beyond the VaR quantile, reported as a positive magnitude. It is more sensitive to tail shape than VaR.",
  },
  {
    term: "Volatility",
    short: "Annualized standard deviation of returns.",
    detail:
      "Daily sample standard deviation × √252. It is backward-looking, symmetric, and can understate jump and regime risk.",
  },
  {
    term: "Beta",
    short: "Sensitivity to benchmark returns.",
    detail:
      "Covariance with the benchmark divided by benchmark variance over the same aligned window. It is a linear, full-sample estimate.",
  },
  {
    term: "Alpha",
    short: "Return not explained by benchmark exposure.",
    detail:
      "The annualized intercept of a CAPM-style regression. It depends on the benchmark, sample, and model specification.",
  },
  {
    term: "GARCH",
    short: "Model where variance depends on past shocks and variance.",
    detail:
      "Generalized autoregressive conditional heteroskedasticity. GARCH(1,1) captures volatility clustering; GJR and EGARCH add asymmetric leverage effects.",
  },
  {
    term: "EWMA volatility",
    short: "Exponentially weighted moving-average volatility.",
    detail:
      "Recent squared returns receive more weight: σ²ₜ = λσ²ₜ₋₁ + (1−λ)r²ₜ. The decay λ is a modeling choice, not estimated here.",
  },
  {
    term: "Parkinson volatility",
    short: "Range-based volatility from high and low prices.",
    detail:
      "sqrt(mean(ln(H/L)² / (4 ln 2))) × √252. More efficient than close-to-close volatility under continuous trading, but sensitive to bad OHLC data.",
  },
  {
    term: "Garman-Klass volatility",
    short: "Range estimator using open, high, low, and close.",
    detail:
      "Uses both the high-low range and the open-close move. Assumes no overnight jumps or microstructure noise.",
  },
  {
    term: "Walk-forward",
    short: "Repeated train-then-test evaluation over time.",
    detail:
      "Parameters are chosen on a trailing training block and applied to the next test block. Unlike a single in-sample backtest, it measures a repeatable process rather than one fitted path.",
  },
  {
    term: "Embargo",
    short: "Gap between training and test observations.",
    detail:
      "Prevents labels that overlap the test period from leaking information. A short embargo is not a full purged k-fold design.",
  },
  {
    term: "Deflated Sharpe ratio",
    short: "Sharpe adjusted for how many strategies were tried.",
    detail:
      "Bailey–López de Prado statistic that raises the hurdle as the number and dispersion of trials grow. It is an approximation and does not fix every selection channel.",
  },
  {
    term: "Block bootstrap",
    short: "Resampling contiguous return blocks.",
    detail:
      "Preserves short-range autocorrelation and volatility clustering within blocks. It cannot invent regimes absent from the sample.",
  },
  {
    term: "Ledoit-Wolf shrinkage",
    short: "Covariance estimator shrunk toward a structured target.",
    detail:
      "Reduces sampling error in covariance estimates by blending the sample covariance with a scaled identity. The intensity is estimated analytically.",
  },
  {
    term: "Risk parity",
    short: "Allocate so each asset contributes equal variance.",
    detail:
      "Solves for weights whose risk contributions are equal. It uses estimated covariance and is not the same as inverse-volatility when correlations differ.",
  },
  {
    term: "Maximum diversification",
    short: "Maximize weighted volatility divided by portfolio volatility.",
    detail:
      "The Choueifaty–Coignard diversification ratio. It depends on the covariance estimate and long-only constraints.",
  },
  {
    term: "SMB",
    short: "Small-minus-big size factor.",
    detail:
      "Return of an equal-weighted small-cap basket minus an equal-weighted large-cap basket. Here the size labels are static synthetic metadata.",
  },
  {
    term: "HML",
    short: "High-minus-low value factor.",
    detail:
      "Return of a value basket minus a growth basket. Classification is static and illustrative in this dataset.",
  },
  {
    term: "RMW",
    short: "Robust-minus-weak profitability factor.",
    detail:
      "Return of a robust-profitability basket minus a weak-profitability basket, using synthetic static labels.",
  },
  {
    term: "CMA",
    short: "Conservative-minus-aggressive investment factor.",
    detail:
      "Return of a conservative-investment basket minus an aggressive-investment basket, using synthetic static labels.",
  },
  {
    term: "Look-ahead bias",
    short: "Using information that was not available at decision time.",
    detail:
      "QuantLab lags signals one bar and aligns factor sorts to prior information. Any remaining same-day close assumptions are documented.",
  },
  {
    term: "Survivorship bias",
    short: "Testing only assets that survived to today.",
    detail:
      "The fixed synthetic universe has no delistings. Real universes need delisting returns and point-in-time membership to avoid upward bias.",
  },
  {
    term: "p-value",
    short: "Probability of data at least this extreme under a null.",
    detail:
      "Not the probability that a hypothesis is true. Many tests increase false discoveries; QuantLab reports multiple-testing caveats separately.",
  },
  {
    term: "Adjusted R²",
    short: "R² penalized for the number of regressors.",
    detail:
      "Useful for comparing nested models on the same sample, but it does not establish out-of-sample predictive value.",
  },
  {
    term: "ROC AUC",
    short: "Probability a positive is ranked above a negative.",
    detail:
      "0.5 is chance for a binary classifier. AUC ignores calibration and can look strong when the positive class is rare.",
  },
  {
    term: "Permutation importance",
    short: "Performance loss when a feature is shuffled.",
    detail:
      "Measured on the test block by permuting one feature at a time. Correlated features can share or hide importance, and one split is noisy.",
  },
  {
    term: "Black-Scholes",
    short: "Closed-form European option price under lognormal returns.",
    detail:
      "Assumes constant volatility, rate, and dividend yield, continuous trading, and no jumps. Real option prices embed volatility smiles and frictions.",
  },
  {
    term: "Delta",
    short: "Sensitivity of option value to the underlying price.",
    detail:
      "∂V/∂S under Black-Scholes. It is a local derivative, not a guarantee of hedge performance over large moves.",
  },
  {
    term: "Gamma",
    short: "Sensitivity of delta to the underlying price.",
    detail:
      "∂²V/∂S². High gamma means delta changes quickly, making discrete hedges less effective.",
  },
  {
    term: "Vega",
    short: "Sensitivity to volatility.",
    detail:
      "Reported per 1.00 (100 percentage points) and per 1 percentage point of volatility.",
  },
  {
    term: "Theta",
    short: "Sensitivity to the passage of time.",
    detail:
      "Reported per year and per calendar day. It assumes the Black-Scholes time decay shape.",
  },
];

export function glossaryEntry(label: string): GlossaryEntry | undefined {
  const normalized = label.toLowerCase().replace(/[()]/g, "").trim();
  return GLOSSARY.find((entry) => {
    const term = entry.term.toLowerCase();
    return normalized === term || normalized.includes(term) || term.includes(normalized);
  });
}
