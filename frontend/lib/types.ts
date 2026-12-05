export interface DataNotice {
  dataset_id: string;
  label: string;
  is_synthetic: boolean;
  source: string;
  source_url: string | null;
  license: string;
  frequency: string;
  price_field: string;
  disclaimer: string;
}

export interface DatasetMeta {
  ticker: string;
  name: string;
  sector: string;
  asset_class: string;
  source: string;
  is_synthetic: boolean;
  frequency: string;
  start: string;
  end: string;
  observations: number;
  fingerprint?: string;
  version?: number;
  adjustment?: string;
  license?: string;
  provider?: string;
  retrieved_at?: string | null;
}

export interface AssetList {
  assets: DatasetMeta[];
  benchmark: string;
  data_notice: DataNotice;
}

export interface MetricSummary {
  observations: number;
  start: string;
  end: string;
  total_return: number;
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  calmar_ratio: number;
  max_drawdown: number;
  max_drawdown_peak: string | null;
  max_drawdown_trough: string | null;
  max_drawdown_recovery: string | null;
  max_drawdown_duration_days: number;
  daily_win_rate: number;
  flat_day_share: number;
  best_day: number;
  worst_day: number;
  var_95: number;
  var_99: number;
  cvar_95: number;
  cvar_99: number;
  beta?: number;
  alpha_annualized?: number;
  correlation?: number;
  tracking_error?: number;
  information_ratio?: number;
  benchmark?: {
    ticker: string | null;
    total_return: number;
    annualized_return: number;
    annualized_volatility: number;
    sharpe_ratio: number;
    max_drawdown: number;
  };
}

export interface YearRow {
  year: number;
  strategy_return: number;
  benchmark_return: number;
}

export interface MarketPrices {
  ticker: string;
  dataset: DatasetMeta;
  range: { start: string; end: string; observations: number };
  prices: { dates: string[]; close: number[]; volume: (number | null)[] };
  benchmark: { ticker: string; dates: string[]; close: number[] };
  summary: MetricSummary;
  yearly: YearRow[];
  limitations: string[];
  data_notice: DataNotice;
}

export interface CompareRow {
  ticker: string;
  dataset: DatasetMeta;
  total_return: number;
  annualized_return: number;
  annualized_volatility: number;
  sharpe_ratio: number;
  sortino_ratio: number;
  max_drawdown: number;
  beta: number | null;
  correlation: number | null;
}

export interface CompareResponse {
  rows: CompareRow[];
  benchmark: string;
  risk_free: number;
  data_notice: DataNotice;
  limitations: string[];
}

export interface BacktestParams {
  strategy: string;
  fast_window: number;
  slow_window: number;
  lookback: number;
  ma_window: number;
  entry_z: number;
  exit_z: number;
  cost_bps: number;
  risk_free: number;
}

export interface Trade {
  entry_date: string;
  exit_date: string | null;
  entry_price: number;
  exit_price: number;
  holding_days: number;
  gross_return: number;
  net_return: number;
  open?: boolean;
}

export interface BacktestResult {
  ticker: string;
  strategy: string;
  strategy_label: string;
  strategy_description: string;
  benchmark_ticker: string;
  params: BacktestParams;
  dates: string[];
  close: number[];
  indicators: Record<string, (number | null)[]>;
  equity: { strategy: number[]; benchmark: number[] };
  drawdown: { strategy: number[]; benchmark: number[] };
  position: number[];
  metrics: MetricSummary;
  cost_drag_annualized: number;
  turnover: { average_daily: number; annualized: number; total: number };
  exposure: number;
  num_trades: number;
  trades: Trade[];
  trades_truncated: number;
  yearly: YearRow[];
  assumptions: string[];
  data_notice: DataNotice;
  dataset: { is_synthetic: boolean; ticker: string; start: string; end: string; observations: number };
  generated_at: string;
}

export interface StrategyInfo {
  id: string;
  label: string;
  description: string;
  parameters: string[];
}

export interface StrategyCatalogue {
  strategies: StrategyInfo[];
  cost_bps: { default: number; range: [number, number] };
  notes: string[];
}

export interface VolatilityResult {
  ticker: string;
  dataset: { ticker: string; is_synthetic: boolean; start: string; end: string; observations: number };
  summary: {
    annualized_volatility: number;
    daily_volatility: number;
    mean_daily_log_return: number;
    annualized_mean_log_return: number;
    min_daily_log_return: number;
    max_daily_log_return: number;
    skewness: number;
    excess_kurtosis: number;
    jarque_bera_statistic: number;
    jarque_bera_pvalue: number;
    simple_return_annualized_volatility: number;
    var_95: number;
    cvar_95: number;
  };
  windows: Record<string, { window: number; annualized_current: number; annualized_mean: number; annualized_max: number; annualized_min: number }>;
  distribution: { bin_centers: number[]; counts: number[]; normal_expected: number[]; mean: number; std: number };
  rolling_payload: {
    dates: string[];
    log_returns: number[];
    rolling: Record<string, (number | null)[]>;
    ewma: { decay: number; values: (number | null)[] };
  };
  ewma: { decay: number; current_annualized: number | null; mean_annualized: number | null; max_annualized: number | null; definition: string };
  range_estimators: {
    available: boolean;
    reason?: string;
    rows: { window: number; parkinson_current: number | null; parkinson_mean: number | null; garman_klass_current: number | null; garman_klass_mean: number | null; close_to_close_current: number | null; close_to_close_mean: number | null }[];
    series?: { dates: string[]; values: (number | null)[] };
    estimator_notes?: Record<string, string>;
    caveats?: string[];
  };
  autocorrelation: {
    available: boolean;
    reason?: string;
    max_lag?: number;
    rows?: { lag: number; return_acf: number; squared_return_acf: number }[];
    ljung_box_returns?: { lag: number; statistic: number; p_value: number }[];
    ljung_box_squared_returns?: { lag: number; statistic: number; p_value: number }[];
    note?: string;
  };
  forecast_evaluation: {
    available: boolean;
    reason?: string;
    split_date?: string;
    test_start?: string;
    test_observations?: number;
    mse?: number;
    qlike?: number;
    constant_variance_mse?: number;
    constant_variance_qlike?: number;
    mse_skill_vs_constant?: number | null;
    qlike_skill_vs_constant?: number | null;
    model?: string;
    note?: string;
  };
  garch_family: {
    available: boolean;
    reason?: string;
    models: { available: boolean; model?: string; reason?: string; aic?: number; bic?: number; persistence?: number; gamma?: number }[];
    best_by_aic?: string;
    note?: string;
    caveats?: string[];
  };
  regimes: {
    available: boolean;
    method?: string;
    thresholds?: { low_upper: number; mid_upper: number };
    rows?: { regime: string; days: number; share: number; average_annualized_vol: number; mean_daily_log_return: number; worst_day: number; best_day: number }[];
    series?: { dates: string[]; values: (number | null)[]; regime: (string | null)[] };
    reason?: string;
  };
  extremes: {
    daily_sigma: number;
    rows: { threshold_sigma: number; observed_count: number; expected_normal_count: number; observed_per_year: number; observed_share: number }[];
    absolute_5pct_count: number;
    absolute_5pct_share: number;
  };
  decades: { decade: string; observations: number; annualized_volatility: number; annualized_mean_return: number; worst_day: number; best_day: number; skewness: number | null; excess_kurtosis: number | null }[];
  garch: {
    available: boolean;
    reason?: string;
    model?: string;
    omega_percent_squared?: number;
    alpha?: number;
    beta?: number;
    persistence?: number;
    half_life_days?: number;
    unconditional_annualized_volatility?: number;
    last_conditional_annualized_volatility?: number;
    forecast_horizon_days?: number;
    forecast_average_annualized_volatility?: number;
    aic?: number;
    bic?: number;
    observations?: number;
    caveats?: string[];
  };
  notes: string[];
  data_notice: DataNotice;
}

export interface RiskResult {
  ticker: string;
  benchmark_ticker: string;
  risk_free: number;
  dataset: { ticker: string; is_synthetic: boolean; start: string; end: string; observations: number };
  summary: MetricSummary;
  statistics: {
    annualized_volatility: number;
    downside_deviation: number;
    beta: number;
    alpha_annualized: number;
    correlation_to_benchmark: number;
    tracking_error: number;
    information_ratio: number;
    upside_capture: number | null;
    downside_capture: number | null;
  };
  tail_risk: { confidence: number; var_historical: number; cvar_historical: number; benchmark_var_historical: number; benchmark_cvar_historical: number }[];
  parametric_tail_risk: {
    rows: { confidence: number; var_normal: number; cvar_normal: number; ten_day_var_normal: number; annualized_mean: number; annualized_volatility: number }[];
    assumption: string;
    ten_day_note: string;
  };
  scenarios: { rows: { scenario: string; return_shock: number; value_change_per_1_unit: number; loss_per_1_unit: number }[]; method: string; caveats: string[] };
  stress_periods: { peak_date: string; trough_date: string; recovery_date: string | null; benchmark_drawdown: number; asset_return_peak_to_trough: number; benchmark_return_peak_to_trough: number; asset_return_through_recovery: number | null; trading_days: number; ongoing: boolean }[];
  rolling_correlation: { window: number; dates: string[]; values: (number | null)[]; mean: number | null; min: number | null; max: number | null; observations: number };
  correlation: { tickers: string[]; matrix: number[][]; observations: number };
  series: {
    dates: string[];
    equity: number[];
    benchmark_equity: number[];
    drawdown: number[];
    benchmark_drawdown: number[];
    returns_histogram: { bin_centers: number[]; counts: number[] };
  };
  yearly: YearRow[];
  notes: string[];
  data_notice: DataNotice;
}

export interface MonteCarloResult {
  ticker: string;
  seed: number;
  horizon_days: number;
  simulations: number;
  initial_value: number;
  parameters: {
    mu: number;
    sigma: number;
    mu_source: string;
    sigma_source: string;
    estimated_mu: number;
    estimated_sigma: number;
    trading_days_per_year: number;
  };
  percentile_bands: Record<string, number[]>;
  dates: string[];
  sample_paths: number[][];
  terminal: {
    mean: number;
    median: number;
    std: number;
    min: number;
    max: number;
    percentiles: Record<string, number>;
  };
  probabilities: { prob_loss: number; prob_gain_10pct: number; prob_loss_10pct: number };
  risk: { var_95_terminal_loss: number; cvar_95_terminal_loss: number };
  as_of: string;
  histogram: { bin_centers: number[]; counts: number[] };
  assumptions: string[];
  data_notice: DataNotice;
}

export interface PortfolioResult {
  assets: string[];
  window: { start: string; end: string; observations: number; return_observations: number };
  risk_free: number;
  annualization: number;
  inputs: {
    expected_annual_returns: number[];
    annual_volatilities: number[];
    correlation: { tickers: string[]; matrix: number[][] };
  };
  weights: Record<string, number[]>;
  portfolio_stats: Record<string, { expected_annual_return: number; annual_volatility: number; sharpe_ratio: number }>;
  covariance_estimate: { method: string; shrinkage_intensity: number };
  clusters: {
    order: string[];
    clusters: { asset: string; cluster: number }[];
    merge_rows: { left: number; right: number; distance: number; cluster_size: number }[];
    method: string;
    caveat: string;
  };
  out_of_sample: {
    available: boolean;
    reason?: string;
    split_date?: string;
    test_start?: string;
    train_observations?: number;
    test_observations?: number;
    method?: string;
    rows?: { portfolio: string; train_expected_return: number; test_total_return: number; test_annualized_return: number; test_annualized_volatility: number; test_sharpe_ratio: number; test_max_drawdown: number }[];
    caveat?: string;
  };
  return_sensitivity: { rows: { return_scale: number; expected_return: number; annual_volatility: number; sharpe_ratio: number; weights: number[] }[]; note: string; caveat: string };
  risk_contributions: {
    portfolio: string;
    variance_pct: Record<string, number>;
    annualized_volatility_contribution: Record<string, number>;
    min_variance_variance_pct: Record<string, number>;
  };
  diversification_ratio: number;
  frontier: { target_return: number; volatility: number; sharpe_ratio: number; weights: number[] }[];
  constraints: Record<string, boolean | number>;
  assumptions: string[];
  data_notice: DataNotice;
}

export interface FactorResult {
  ticker: string;
  factors: string[];
  risk_free: number;
  window: { start: string; end: string; observations: number };
  model: {
    specification: string;
    estimator: string;
    hac_maxlags: number;
    confidence_level: number;
    alpha_annualized: number;
  };
  loadings: {
    factor: string;
    coefficient: number;
    std_error: number;
    t_stat: number;
    p_value: number;
    ci_low: number;
    ci_high: number;
    significant_5pct: boolean;
  }[];
  fit: {
    r_squared: number;
    adjusted_r_squared: number;
    f_statistic: number;
    f_pvalue: number;
    aic: number;
    bic: number;
    residual_std_error: number;
  };
  diagnostics: {
    jarque_bera_statistic: number;
    jarque_bera_pvalue: number;
    jarque_bera_normal_residuals_5pct: boolean;
    durbin_watson: number;
    breusch_pagan_statistic: number;
    breusch_pagan_pvalue: number;
    variance_inflation_factors: Record<string, number | null>;
    condition_number: number;
  };
  factor_statistics: { factor: string; mean_annualized: number; annualized_volatility: number; sharpe: number }[];
  factor_correlation: { factors: string[]; matrix: number[][] };
  residual_histogram: { bin_centers: number[]; counts: number[] };
  factor_definitions: Record<string, { description: string; construction: string }>;
  model_comparison: {
    split_date: string | null;
    rows: { model: string; factors: string[]; train_observations: number; test_observations: number; r_squared: number; adjusted_r_squared: number; aic: number; bic: number; alpha_annualized: number; alpha_p_value: number; oos_r_squared: number | null; oos_rmse: number; oos_mae: number }[];
    best_oos: string | null;
    method: string;
    caveat: string;
  };
  rolling_exposures: {
    window: number;
    dates: string[];
    series: Record<string, (number | null)[]>;
    summary: { factor: string; current: number | null; mean: number | null; min: number | null; max: number | null }[];
    note: string;
  };
  notes: string[];
  data_notice: DataNotice;
}

export interface ExperimentListItem {
  id: string;
  name: string;
  ticker: string;
  strategy: string;
  start_date: string | null;
  end_date: string | null;
  created_at: string;
  strategy_label: string | null;
  metrics: MetricSummary | null;
  dataset: { is_synthetic: boolean; ticker: string; start: string; end: string; observations: number } | null;
}

export interface ExperimentDetail extends ExperimentListItem {
  notes: string;
  params: BacktestParams;
  summary: {
    strategy_label: string;
    num_trades: number;
    turnover: { average_daily: number; annualized: number; total: number };
    exposure: number;
    cost_drag_annualized: number;
    benchmark_ticker: string;
    assumptions: string[];
    data_notice: DataNotice;
    dataset: { is_synthetic: boolean; ticker: string; start: string; end: string; observations: number } | null;
  };
  has_results_csv: boolean;
  results_csv_url: string;
  report_url: string;
}

export interface MacroStatus {
  available: boolean;
  status: string;
  reason: string;
  provider?: string;
  source_url?: string;
  license?: string;
  retrieved_at?: string;
  coverage?: { start: string; end: string };
  caveats?: string[];
  available_series: {
    series_id: string;
    title: string;
    provider: string;
    units: string;
    frequency: string;
    seasonal_adjustment: string;
    start: string;
    end: string;
    observations: number;
    missing_values: number;
  }[];
  checked_at?: string;
}

export interface MacroDashboard {
  available: boolean;
  dataset: { dataset_id: string; label: string; provider: string; source_url: string; license: string; retrieved_at: string; start: string; end: string; is_synthetic: false };
  series: {
    series_id: string;
    dates: string[];
    values: number[];
    summary: { series_id: string; title: string; provider: string; units: string; frequency: string; seasonal_adjustment: string; latest: number; latest_date: string; year_ago: number | null; change_vs_year_ago: number | null; percent_change_vs_year_ago: number | null; min: number; max: number; observations: number };
  }[];
  correlation: { tickers: string[]; matrix: (number | null)[][]; method: string; common_observations: number };
  yield_curve: {
    latest: { date: string; two_year: number; ten_year: number; spread_10y_2y: number; inverted: boolean };
    inversion_share: number;
    inversion_days: number;
    observations: number;
    dates: string[];
    two_year: number[];
    ten_year: number[];
    spread: number[];
    note: string;
  };
  recessions: { start: string; end: string | null; months: number; ongoing?: boolean }[];
  caveats: string[];
  generated_at: string;
}

export interface DatasetQuality {
  ticker: string;
  dataset: DatasetMeta;
  coverage: { start: string; end: string; observations: number; expected_business_days: number; missing_business_days: number; duplicate_dates_in_source: number };
  missing_values: Record<string, number>;
  quality: { nonpositive_close: number; invalid_high_low: number; extreme_returns_over_20pct: number; returns_observations: number };
  descriptive: { first_close: number; last_close: number; min_close: number; max_close: number; mean_daily_return: number; daily_volatility: number; annualized_volatility: number; skewness: number | null; excess_kurtosis: number | null; best_day: number | null; worst_day: number | null };
  warnings: string[];
  method: string;
  data_notice: DataNotice;
  generated_at: string;
}

export interface WalkForwardResult {
  ticker: string;
  strategy: string;
  strategy_label: string;
  benchmark_ticker: string;
  method: string;
  parameters: { train_days: number; test_days: number; embargo_days: number; cost_bps: number; candidate_count: number; folds: number };
  coverage: { start: string; end: string; observations: number; share_of_available_sample: number };
  folds: { fold: number; train_start: string; train_end: string; test_start: string; test_end: string; embargo_days: number; selected_params: Record<string, number>; selection_key: string; train_sharpe: number; train_observations: number; test_observations: number; test_total_return: number; test_sharpe: number; test_max_drawdown: number; trials: number }[];
  selection_stability: { params: string; folds_selected: number; share: number }[];
  dates: string[];
  equity: { strategy: number[]; benchmark: number[] };
  drawdown: { strategy: number[] };
  position: number[];
  returns: number[];
  metrics: MetricSummary;
  turnover: { average_daily: number; annualized: number; total: number };
  caveats: string[];
  data_notice: DataNotice;
  generated_at: string;
}

export interface DiagnosticsResult {
  ticker: string;
  strategy: string;
  selected_params: Record<string, number>;
  selection_basis: string;
  sensitivity: {
    rows: { fast_window?: number; slow_window?: number; lookback?: number; ma_window?: number; total_return: number; annualized_return: number; annualized_volatility: number; sharpe_ratio: number; max_drawdown: number; observations: number }[];
    heatmap: { x: number[]; y: number[]; z: (number | null)[][]; metric: string } | null;
    best: Record<string, number>;
    trials: number;
    method: string;
    caveats: string[];
  };
  bootstrap: {
    method: string;
    confidence: number;
    block_size: number;
    simulations: number;
    seed: number;
    intervals: Record<string, { low: number; high: number; median: number; observed: number }>;
    probability_sharpe_below_zero: number;
    probability_negative_total_return: number;
    caveats: string[];
  };
  deflated_sharpe: { daily_sharpe: number; annualized_sharpe: number; trials: number; expected_max_daily_sharpe_under_null: number; probabilistic_sharpe_ratio: number; deflated_sharpe_ratio: number; observations: number; skewness: number; kurtosis: number; method: string; caveats: string[] };
  data_notice: DataNotice;
}

export interface MultiAssetResult {
  assets: string[];
  mode: string;
  mode_label: string;
  benchmark_ticker: string;
  parameters: { rebalance_days: number; lookback: number; cost_bps: number; slippage_bps: number; execution_delay_bars: number; max_weight: number; initial_capital: number; risk_free: number };
  window: { start: string; end: string; observations: number; rebalances: number };
  dates: string[];
  equity: { strategy: number[]; benchmark: number[] };
  drawdown: { strategy: number[] };
  weights_history: { decision_date: string; execution_date: string; weights: Record<string, number>; cash_weight: number; portfolio_value: number; turnover: number; cost: number }[];
  trades: { date: string; decision_date: string; notional: number; turnover_pct: number; cost: number }[];
  trades_truncated: number;
  total_cost: number;
  cost_drag_pct_of_initial: number;
  turnover: { total: number; per_rebalance: number; annualized: number };
  metrics: MetricSummary;
  yearly: YearRow[];
  constraints: Record<string, boolean | number>;
  assumptions: string[];
  data_notice: DataNotice;
}

export interface MLResult {
  ticker: string;
  task: string;
  target: string;
  features: string[];
  split: { train_start: string; train_end: string; test_start: string; test_end: string; train_rows: number; test_rows: number; purged_rows: number; note: string };
  protocol: { cv: string; scaling: string; selection: string; seed: number; test_fraction: number };
  models: {
    model: string;
    cv_mean: number;
    cv_std: number;
    train_score: number;
    test_metrics: Record<string, number | null>;
    primary_test_score: number;
    overfit_gap: number;
    model_card: { model: string; description: string; features: string[]; hyperparameters_constrained: boolean; caveat: string };
  }[];
  best_by_cv: string;
  baseline: { model: string; test_metrics: Record<string, number | null>; cv_mean: number };
  permutation_importance: { feature: string; mean_importance: number; std_importance: number }[];
  error_analysis: { date: string; actual: number; predicted: number; absolute_error: number }[];
  class_balance: { positive_share_train: number | null; positive_share_test: number | null };
  model_card: { intended_use: string; data: string; limitations: string[]; ethical_note: string };
  data_notice: DataNotice;
}

export interface AdvancedMonteCarloResult {
  tickers: string[];
  portfolio_label: string;
  method: string;
  method_label: string;
  seed: number;
  horizon_days: number;
  simulations: number;
  initial_value: number;
  block_size: number | null;
  as_of: string;
  assets: { ticker: string; annualized_log_return: number; annualized_volatility: number; terminal_median_multiple: number }[];
  correlation: { tickers: string[]; matrix: number[][] } | null;
  dates: string[];
  percentile_bands: Record<string, number[]>;
  sample_paths: number[][];
  terminal: { mean: number; median: number; std: number; min: number; max: number; percentiles: Record<string, number> };
  probabilities: Record<string, number>;
  risk: { var_95_terminal_loss: number; cvar_95_terminal_loss: number };
  drawdown_distribution: { mean: number; median: number; percentiles: Record<string, number>; worst: number; note: string };
  histogram: { bin_centers: number[]; counts: number[] };
  drawdown_histogram: { bin_centers: number[]; counts: number[] };
  convergence: { running: { simulations: number; mean: number; median: number; std_error_mean: number | null }[]; last_relative_median_changes: number[]; converged_heuristic: boolean; relative_standard_error_of_mean: number; note: string };
  assumptions: string[];
  data_notice: DataNotice;
}

export interface OptionResult {
  inputs: { spot: number; strike: number; time_years: number; rate: number; volatility: number; dividend_yield: number; option_type: string };
  price: number;
  d1: number;
  d2: number;
  discount_factor_rate: number;
  discount_factor_dividend: number;
  greeks: { delta: number; gamma: number; vega_per_1_00_vol: number; vega_per_1_percentage_point: number; theta_per_year: number; theta_per_calendar_day: number; rho_per_1_00_rate: number; rho_per_1_percentage_point: number };
  put_call_parity: { call_value: number; put_value: number; call_minus_put: number; spot_discounted_minus_strike_discounted: number; difference: number };
  assumptions: string[];
  implied_volatility?: { implied_volatility: number; target_price: number; repriced_value: number; iterations: number; tolerance: number; note: string };
}

export interface ResearchRunSummary {
  id: string;
  name: string;
  method: string;
  created_at: string;
  metrics: Record<string, number | string | null>;
  summary: { method?: string; method_notes?: string[]; limitations?: string[]; headline?: Record<string, number | string | null> };
  results_csv_url: string;
  report_url: string;
  manifest_url: string;
}

export interface ResearchProject {
  id: string;
  name: string;
  hypothesis: string;
  description: string;
  assumptions: string[];
  limitations: string[];
  created_at: string;
  updated_at: string;
  run_count: number;
  runs: ResearchRunSummary[];
}

export interface ResearchRun {
  id: string;
  project_id: string;
  name: string;
  method: string;
  notes: string;
  created_at: string;
  metrics: Record<string, number | string | null>;
  summary: { method?: string; method_notes?: string[]; limitations?: string[]; headline?: Record<string, number | string | null> };
  config: Record<string, unknown>;
  datasets: DatasetMeta[];
  data_notice: DataNotice;
  results_csv_url: string;
  report_url: string;
  manifest_url: string;
}

export interface LongRunProvenance {
  dataset_id: string;
  title: string;
  compiler: string;
  source_url: string;
  citation: string;
  license: string;
  frequency: string;
  units: string;
  coverage: { start: string; end: string; months: number; years: number };
  adjustment_methodology: Record<string, string>;
  missing_values: Record<string, number>;
  derived_returns: string;
  known_limitations: string[];
  processed_at: string;
  source_file: { retrieval: string; name: string; bytes: number; sha256: string };
  output_file: { name: string; bytes: number; sha256: string; rows: number };
}

export interface LongRunDecade {
  decade: string;
  months: number;
  annualized_volatility: number;
  volatility_ci_low: number;
  volatility_ci_high: number;
  annualized_geometric_return: number;
  annualized_arithmetic_return: number;
  worst_month: number;
  best_month: number;
  share_negative_months: number;
  skewness: number;
  excess_kurtosis: number;
}

export interface LongRunResult {
  dataset: {
    dataset_id: string;
    label: string;
    is_synthetic: false;
    frequency: string;
    annualization: number;
    start: string;
    end: string;
    months: number;
    source: string;
    license: string;
    provenance: LongRunProvenance;
  };
  summary: {
    months: number;
    return_observations: number;
    annualized_volatility: number;
    volatility_ci_low: number;
    volatility_ci_high: number;
    annualized_geometric_return: number;
    annualized_arithmetic_return: number;
    simple_return_annualized_volatility: number;
    monthly_volatility: number;
    mean_monthly_log_return: number;
    sharpe_ratio_zero_rate: number;
    skewness: number;
    excess_kurtosis: number;
    jarque_bera_statistic: number;
    jarque_bera_p_value: number;
    worst_month: number;
    worst_month_date: string;
    best_month: number;
    best_month_date: string;
    share_negative_months: number;
    max_drawdown: number;
    max_drawdown_trough: string;
    current_rolling_volatility: number | null;
    current_rolling_window_months: number;
    current_rolling_volatility_percentile: number | null;
    total_growth_multiple: number;
    years: number;
  };
  series: {
    dates: string[];
    index_level: number[];
    drawdown: number[];
    rolling_12m_volatility: (number | null)[];
    rolling_long_volatility: (number | null)[];
    rolling_long_window_months: number;
  };
  annual_returns: { year: number; total_return: number; observations: number }[];
  decades: LongRunDecade[];
  subperiods: {
    period: string;
    months: number;
    annualized_volatility: number;
    volatility_ci_low: number;
    volatility_ci_high: number;
    annualized_geometric_return: number;
    worst_month: number;
    best_month: number;
  }[];
  tail_events: {
    quantile_01_monthly_return: number;
    quantile_05_monthly_return: number;
    months_below_minus_10pct: number;
    months_below_minus_20pct: number;
    worst_twelve_month_return: number;
    drawdown_episodes: {
      peak_date: string;
      trough_date: string;
      recovery_date: string | null;
      depth: number;
      months_to_trough: number;
      months_to_recover: number | null;
    }[];
  };
  statistical_tests: {
    ljung_box_returns: { lag: number; statistic: number; p_value: number }[];
    ljung_box_squared_returns: { lag: number; statistic: number; p_value: number }[];
    augmented_dickey_fuller_log_level: { statistic: number; p_value: number; interpretation: string };
    augmented_dickey_fuller_returns: { statistic: number; p_value: number; interpretation: string };
    variance_ratios: { horizon_months: number; variance_ratio: number; z_statistic: number | null; p_value: number | null }[];
    breaks: {
      mean: { sup_statistic: number; bootstrap_p_value: number; break_date: string | null; note: string };
      variance: { sup_statistic: number; bootstrap_p_value: number; break_date: string | null; note: string };
      hansen_instability: { statistic: number; p_value: number } | null;
      caveats: string[];
    };
    subperiod_difference_1946_minus_pre1946: {
      difference: number;
      ci_low: number;
      ci_high: number;
      share_of_draws_above_zero: number;
      method: string;
    };
    volatility_trend: {
      available: boolean;
      log_volatility_slope_per_year?: number;
      percent_change_per_decade?: number;
      slope_p_value?: number;
      spearman_rho?: number;
      method?: string;
      caveat?: string;
    };
  };
  notes: string[];
}

export interface NetworkNodeResult {
  id: string;
  name: string;
  kind: string;
  x: number;
  y: number;
  external_assets: number;
  external_assets_after_shock: number;
  external_liabilities: number;
  capital_buffer_before_shock: number;
  asset_class_exposures: Record<string, number>;
  total_liabilities: number;
  payments: number;
  shortfall: number;
  payment_ratio: number;
  default_clearing: boolean;
  default_threshold: boolean;
  credit_losses: number;
  outside_payment: number;
  degree_out: number;
  degree_in: number;
  weighted_out: number;
  weighted_in: number;
  eigenvector_centrality: number;
  betweenness_centrality: number;
  net_exposure: number;
}

export interface NetworkResult {
  network: {
    id: string;
    label: string;
    description: string;
    hypothetical: true;
    nodes: NetworkNodeResult[];
    edges: { source: string; target: string; amount: number; paid: number; payment_ratio: number }[];
  };
  parameters: { model: string; shock: Record<string, number>; lgd: number; loss_given_default: number; tolerance: number; preset: string | null };
  shock_detail: { id: string; weighted_shock: number; asset_loss: number; assets_before: number; assets_after: number }[];
  clearing: {
    iterations: number;
    converged: boolean;
    total_liabilities: number;
    total_payments: number;
    total_shortfall: number;
    shortfall_ratio: number;
    default_count: number;
    default_ids: string[];
    outside_payments: number;
    method: string;
  };
  contagion: {
    model: string;
    lgd: number;
    rounds: { round: number; new_default_ids: string[]; cumulative_default_ids: string[]; cumulative_default_count: number; total_credit_losses: number }[];
    default_count: number;
    default_ids: string[];
    total_credit_losses: number;
    resolved: boolean;
    method: string;
  };
  graph: {
    node_metrics: { id: string }[];
    total_interbank_exposure: number;
    density: number;
    edges: number;
    hhi_outgoing_exposure: number;
    top5_outgoing_share: number;
    max_degree_out: number;
    mean_degree_out: number;
    degree_out_distribution: Record<string, number>;
    notes: string[];
  };
  system_metrics: {
    institution_count: number;
    edge_count: number;
    total_interbank_exposure: number;
    total_external_assets: number;
    total_external_assets_after_shock: number;
    aggregate_asset_loss: number;
    aggregate_capital_buffer: number;
    leverage_ratio: number;
    clearing_default_count: number;
    threshold_default_count: number;
    clearing_shortfall_ratio: number;
    density: number;
    hhi_outgoing_exposure: number;
    top5_outgoing_share: number;
  };
  assumptions: string[];
  notice: string;
  notes: string[];
}

export interface NetworkPreset {
  id: string;
  label: string;
  description: string;
  nodes: number;
  edges: number;
  check: string;
}

export interface NetworkPresetList {
  presets: NetworkPreset[];
  asset_classes: string[];
  notice: string;
}

export interface NetworkComparison {
  rows: {
    preset: string;
    label: string;
    institutions: number;
    edges: number;
    density: number;
    hhi_outgoing_exposure: number;
    clearing_defaults: number;
    clearing_shortfall_ratio: number;
    threshold_defaults: number;
    threshold_rounds: number;
    aggregate_asset_loss: number;
  }[];
  shock: Record<string, number>;
  lgd: number;
  notice: string;
  caveats: string[];
}

export type AuditSeverity = "critical" | "high" | "medium" | "low" | "info";

export interface AuditFinding {
  check: string;
  title: string;
  severity: AuditSeverity;
  category: string;
  evidence: string;
  interpretation: string;
  limitation: string;
  action: string;
}

export interface ResearchAuditResult {
  ticker: string;
  protocol: {
    strategy: string;
    cost_bps: number;
    signal_lag: number;
    parameter_trials: number;
    train_start: string | null;
    train_end: string | null;
    test_start: string | null;
    test_end: string | null;
    stated_out_of_sample: boolean;
    risk_free: number;
    minimum_observations: number;
  };
  dataset: { ticker: string; start: string; end: string; observations: number; return_observations: number; is_synthetic: boolean };
  sample: {
    observations: number;
    mean_daily_return: number;
    daily_volatility: number;
    annualized_volatility: number;
    annualized_sharpe_zero_rate: number | null;
    skewness: number | null;
    excess_kurtosis: number | null;
    effective_sample: number;
    max_abs_return: number | null;
  };
  findings: AuditFinding[];
  checks: { check: string; label: string; passed: boolean; detail: string; worst_severity: AuditSeverity }[];
  scorecard: {
    checks_run: number;
    checks_passed: number;
    severity_counts: Record<AuditSeverity, number>;
    verdict: string;
    verdict_detail: string;
    not_a_validation_score: string;
  };
  selection: Record<string, unknown> | null;
  undetectable_risks: string[];
  method: string;
  data_notice: DataNotice;
  generated_at: string;
}

export interface WorkflowPortSpec {
  [port: string]: string;
}

export interface WorkflowNodeType {
  type: string;
  label: string;
  category: string;
  description: string;
  inputs: WorkflowPortSpec;
  outputs: WorkflowPortSpec;
  params: Record<string, { type: string; default: unknown; min?: number; max?: number; options?: string[] }>;
}

export interface WorkflowCatalogue {
  node_types: WorkflowNodeType[];
  data_types: string[];
  limits: { max_nodes: number; max_edges: number };
  rules: string[];
}

export interface WorkflowNode {
  id: string;
  type: string;
  params: Record<string, unknown>;
  x?: number;
  y?: number;
}

export interface WorkflowEdge {
  source: string;
  source_port: string;
  target: string;
  target_port: string;
}

export interface WorkflowDefinition {
  name: string;
  nodes: WorkflowNode[];
  edges: WorkflowEdge[];
}

export interface WorkflowValidation {
  valid: boolean;
  errors: { node: string | null; port: string | null; message: string }[];
  warnings: string[];
  node_count: number;
  edge_count: number;
  hash: string;
}

export interface WorkflowRunResult {
  workflow: { name: string; hash: string; node_count: number; edge_count: number; nodes: WorkflowNode[]; edges: WorkflowEdge[] };
  validation: WorkflowValidation;
  results: {
    summary: MetricSummary;
    headline: {
      total_return: number;
      annualized_return: number;
      annualized_volatility: number;
      sharpe_ratio: number;
      sortino_ratio: number;
      max_drawdown: number;
      calmar_ratio: number;
      observations: number;
    };
    dates: string[];
    equity: number[];
    benchmark_equity: number[];
    drawdown: number[];
    position: number[];
    cost_drag_annualized: number;
    turnover_total: number;
    exposure: number;
    benchmark_label: string;
  };
  execution_log: { node: string; type: string; detail: string; observations?: number; signal_share?: number; sharpe_ratio?: number }[];
  assumptions: string[];
  data_notice: DataNotice;
  generated_at: string;
}

export interface WorkflowExample {
  id: string;
  name: string;
  level: string;
  question: string;
  workflow: WorkflowDefinition;
}
