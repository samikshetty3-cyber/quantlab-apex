"use client";

import { ExternalLink, ShieldCheck } from "lucide-react";
import type { Data } from "plotly.js";
import { useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio, signedPct, toneFor } from "@/lib/format";
import type { LongRunResult } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const WINDOWS = [
  { months: 12, label: "1 yr" },
  { months: 36, label: "3 yr" },
  { months: 60, label: "5 yr" },
  { months: 120, label: "10 yr" },
];

function significance(p: number | null | undefined): string {
  if (p === null || p === undefined || !Number.isFinite(p)) return "n/a";
  if (p < 0.001) return "p < 0.001";
  return `p = ${p.toFixed(4)}`;
}

export default function LongRunPage() {
  const [windowMonths, setWindowMonths] = useState(60);
  const query = useApi<LongRunResult>(`/v1/market/long-run?window_months=${windowMonths}`);
  const result = query.data;

  const indexTrace: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "Real total return index",
          x: result.series.dates,
          y: result.series.index_level,
          line: { color: CHART_COLORS.accent, width: 1.4 },
          hovertemplate: "%{x}<br>index %{y:.1f}<extra></extra>",
        },
      ]
    : [];

  const volatilityTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "12-month realized",
          x: result.series.dates,
          y: result.series.rolling_12m_volatility,
          line: { color: CHART_COLORS.warning, width: 1 },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>12m</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: `${result.series.rolling_long_window_months}-month realized`,
          x: result.series.dates,
          y: result.series.rolling_long_volatility,
          line: { color: CHART_COLORS.accent, width: 1.6 },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>rolling</extra>",
        },
      ]
    : [];

  const decadeTraces: Data[] = result
    ? [
        {
          type: "bar",
          name: "Annualized volatility",
          x: result.decades.map((row) => row.decade),
          y: result.decades.map((row) => row.annualized_volatility),
          marker: { color: "rgba(61, 214, 232, 0.4)", line: { color: CHART_COLORS.accent, width: 0.6 } },
          error_y: {
            type: "data",
            symmetric: false,
            array: result.decades.map((row) => row.volatility_ci_high - row.annualized_volatility),
            arrayminus: result.decades.map((row) => row.annualized_volatility - row.volatility_ci_low),
            color: CHART_COLORS.muted,
            thickness: 0.8,
            width: 2,
          },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>vol</extra>",
        },
      ]
    : [];

  const tests = result?.statistical_tests;
  const testRows = tests
    ? [
        {
          test: "Ljung-Box, returns",
          detail: `lag ${tests.ljung_box_returns[0].lag}`,
          statistic: tests.ljung_box_returns[0].statistic,
          p: tests.ljung_box_returns[0].p_value,
          reading: "Serial dependence in raw returns",
        },
        {
          test: "Ljung-Box, squared returns",
          detail: `lag ${tests.ljung_box_squared_returns[0].lag}`,
          statistic: tests.ljung_box_squared_returns[0].statistic,
          p: tests.ljung_box_squared_returns[0].p_value,
          reading: "Volatility clustering",
        },
        {
          test: "ADF, log price level",
          detail: "unit root",
          statistic: tests.augmented_dickey_fuller_log_level.statistic,
          p: tests.augmented_dickey_fuller_log_level.p_value,
          reading: "Index level is non-stationary",
        },
        {
          test: "ADF, log returns",
          detail: "unit root",
          statistic: tests.augmented_dickey_fuller_returns.statistic,
          p: tests.augmented_dickey_fuller_returns.p_value,
          reading: "Returns are stationary",
        },
        ...tests.variance_ratios.map((row) => ({
          test: "Variance ratio",
          detail: `${row.horizon_months} months`,
          statistic: row.variance_ratio,
          p: row.p_value,
          reading: row.variance_ratio > 1 ? "Above a random walk" : "Below a random walk",
        })),
        {
          test: "Sup-Wald mean break",
          detail: tests.breaks.mean.break_date ?? "—",
          statistic: tests.breaks.mean.sup_statistic,
          p: tests.breaks.mean.bootstrap_p_value,
          reading: "Single unknown break in the mean",
        },
        {
          test: "Sup-F variance break",
          detail: tests.breaks.variance.break_date ?? "—",
          statistic: tests.breaks.variance.sup_statistic,
          p: tests.breaks.variance.bootstrap_p_value,
          reading: "Single unknown break in the variance",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Real public data · 1871–2024"
        title="Long-Run Equity Volatility"
        description="Monthly real total returns of U.S. equities over 150 years: descriptive statistics, decade and subperiod comparisons, heteroskedasticity-robust tests, bootstrap intervals, and structural-break diagnostics. This is the only multi-decade real dataset in QuantLab; every other bundled series is synthetic."
        actions={
          <>
            <Badge variant="accent">public data · not synthetic</Badge>
            <Badge variant="outline">monthly · annualized with 12 periods</Badge>
          </>
        }
      />

      <div className="mb-4 flex flex-col gap-2 rounded-md border border-line bg-surface px-3 py-2.5 lg:flex-row lg:items-end">
        <div className="flex flex-wrap items-center gap-2">
          <span className="label-caps">Rolling window</span>
          {WINDOWS.map((option) => (
            <Button
              key={option.months}
              size="sm"
              variant={option.months === windowMonths ? "default" : "outline"}
              onClick={() => setWindowMonths(option.months)}
              aria-pressed={option.months === windowMonths}
            >
              {option.label}
            </Button>
          ))}
        </div>
        <div className="flex items-center gap-2 text-[10px] text-faint lg:ml-auto">
          <ShieldCheck className="size-3.5" aria-hidden />
          Snapshot, not a live feed. Values are revision-prone.
        </div>
      </div>

      {query.error ? <ErrorBlock message={query.error} onRetry={query.reload} /> : null}
      {query.loading && !result ? <LoadingBlock label="Loading the long-run snapshot…" /> : null}

      {result ? (
        <>
          <div className="mb-4 flex flex-col gap-2 rounded-md border border-accent/30 bg-accent/5 px-4 py-3 text-[10px] leading-relaxed text-muted">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-ink">{result.dataset.label}</span>
              <Badge variant="accent">real</Badge>
              <span>{result.dataset.start} → {result.dataset.end} · {result.dataset.months.toLocaleString()} months</span>
            </div>
            <div>
              <span className="text-faint">Compiler:</span> {result.dataset.provenance.compiler} ·{" "}
              <span className="text-faint">Returns:</span> dividends reinvested, CPI-deflated ·{" "}
              <span className="text-faint">SHA-256:</span>{" "}
              <span className="font-mono">{result.dataset.provenance.output_file.sha256.slice(0, 16)}…</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <a
                href={result.dataset.provenance.source_url}
                target="_blank"
                rel="noreferrer noopener"
                className="inline-flex items-center gap-1 text-accent underline decoration-dotted underline-offset-2"
              >
                Source dataset <ExternalLink className="size-2.5" aria-hidden />
              </a>
              <span className="text-faint">· {result.dataset.license.split(".")[0]}.</span>
            </div>
            <p className="text-[10px] text-faint">
              Contrast with the rest of the terminal: `QLX-*` tickers are deterministic synthetic series and are
              labeled as such in every response. This page uses a locally built public snapshot and never mixes the two.
            </p>
          </div>

          <MetricStrip>
            <Metric
              label="Annualized volatility"
              value={pct(result.summary.annualized_volatility)}
              sub={`95% CI ${pct(result.summary.volatility_ci_low)}–${pct(result.summary.volatility_ci_high)}`}
            />
            <Metric
              label="Real geometric return"
              value={signedPct(result.summary.annualized_geometric_return)}
              sub={`${result.summary.years.toFixed(1)} years`}
              tone={toneFor(result.summary.annualized_geometric_return)}
            />
            <Metric
              label="Max drawdown"
              value={pct(result.summary.max_drawdown, 1)}
              sub={`trough ${result.summary.max_drawdown_trough}`}
              tone="negative"
            />
            <Metric
              label={`Current ${result.summary.current_rolling_window_months}m vol`}
              value={pct(result.summary.current_rolling_volatility)}
              sub={
                result.summary.current_rolling_volatility_percentile === null
                  ? "insufficient history"
                  : `${result.summary.current_rolling_volatility_percentile.toFixed(0)}th percentile of history`
              }
            />
            <Metric
              label="Worst month"
              value={signedPct(result.summary.worst_month)}
              sub={result.summary.worst_month_date}
              tone="negative"
            />
            <Metric
              label="Excess kurtosis"
              value={ratio(result.summary.excess_kurtosis)}
              sub="normal = 0"
            />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Real total return index</CardTitle>
                  <CardDescription>
                    Logarithmic scale. Cumulative return with dividends reinvested and deflated by the CPI, rescaled
                    to 100 at the first observation.
                  </CardDescription>
                </div>
                <Badge variant="outline">{result.dataset.annualization}/yr</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={indexTrace}
                  height={300}
                  ariaLabel="Log-scale real total return index of U.S. equities from 1871 to 2024"
                  layout={{
                    yaxis: { type: "log", title: { text: "Index (log)", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 56, r: 12, t: 8, b: 30 },
                  }}
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Realized volatility through time</CardTitle>
                  <CardDescription>
                    Trailing sample standard deviation of monthly log returns × √12. The two windows answer different
                    questions: the short window reacts quickly, the long window is more stable.
                  </CardDescription>
                </div>
                <Badge variant="outline">σ × √12</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={volatilityTraces}
                  height={300}
                  ariaLabel="Rolling 12-month and multi-year annualized realized volatility"
                  layout={{
                    yaxis: { tickformat: ".0%", title: { text: "Annualized volatility", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 56, r: 12, t: 8, b: 30 },
                  }}
                />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Volatility by decade</CardTitle>
                  <CardDescription>
                    Bars are decade point estimates; whiskers are 95% moving-block bootstrap intervals. Overlapping
                    intervals mean decade rankings are not precise.
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={decadeTraces}
                  height={280}
                  ariaLabel="Decade annualized volatility with bootstrap confidence intervals"
                  layout={{
                    yaxis: { tickformat: ".0%", title: { text: "Annualized volatility", font: { size: 10 } } },
                    xaxis: { title: { text: "Decade", font: { size: 10 } } },
                    margin: { l: 56, r: 12, t: 8, b: 36 },
                  }}
                />
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Tail events</CardTitle>
                  <CardDescription>Month-end closes, so intra-month losses are larger than shown.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Worst 1% of months</span>
                  <span className="tnum text-negative">{pct(result.tail_events.quantile_01_monthly_return)}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Worst rolling 12 months</span>
                  <span className="tnum text-negative">{pct(result.tail_events.worst_twelve_month_return, 1)}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Months worse than −10%</span>
                  <span className="tnum">{result.tail_events.months_below_minus_10pct}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Months worse than −20%</span>
                  <span className="tnum">{result.tail_events.months_below_minus_20pct}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Negative months</span>
                  <span className="tnum">{pct(result.summary.share_negative_months, 1)}</span>
                </div>
                <div className="flex justify-between gap-2">
                  <span className="text-faint">Skewness</span>
                  <span className="tnum">{ratio(result.summary.skewness)}</span>
                </div>
                <p className="border-t border-line pt-2 text-[10px] text-faint">
                  Jarque-Bera {num(result.summary.jarque_bera_statistic, 1)} ({significance(result.summary.jarque_bera_p_value)}):
                  the normal model is rejected, so normal-based risk figures understate tails.
                </p>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <div>
                <CardTitle>Decade detail</CardTitle>
                <CardDescription>
                  Partial decades carry more sampling error: the 1870s and 2020s do not cover ten full years.
                </CardDescription>
              </div>
            </CardHeader>
            <CardContent className="p-0">
              <TableWrap>
                <Table>
                  <THead>
                    <tr>
                      <TH>Decade</TH>
                      <THRight>Months</THRight>
                      <THRight>Ann. volatility</THRight>
                      <THRight>95% interval</THRight>
                      <THRight>Geometric return</THRight>
                      <THRight>Worst month</THRight>
                      <THRight>Negative months</THRight>
                      <THRight>Skew</THRight>
                    </tr>
                  </THead>
                  <TBody>
                    {result.decades.map((row) => (
                      <TR key={row.decade}>
                        <TD className="text-ink">{row.decade}</TD>
                        <TDRight>{row.months}</TDRight>
                        <TDRight>{pct(row.annualized_volatility)}</TDRight>
                        <TDRight className="text-faint">
                          {pct(row.volatility_ci_low)}–{pct(row.volatility_ci_high)}
                        </TDRight>
                        <TDRight className={row.annualized_geometric_return >= 0 ? "text-positive" : "text-negative"}>
                          {signedPct(row.annualized_geometric_return)}
                        </TDRight>
                        <TDRight className="text-negative">{signedPct(row.worst_month)}</TDRight>
                        <TDRight>{pct(row.share_negative_months, 1)}</TDRight>
                        <TDRight>{ratio(row.skewness)}</TDRight>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              </TableWrap>
            </CardContent>
          </Card>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Subperiod comparison</CardTitle>
                  <CardDescription>
                    Post-1946 volatility is lower by {pct(Math.abs(tests?.subperiod_difference_1946_minus_pre1946.difference ?? 0))};
                    the bootstrap interval only just excludes zero, and this contrast was not pre-specified as a formal test.
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Period</TH>
                        <THRight>Months</THRight>
                        <THRight>Ann. volatility</THRight>
                        <THRight>95% interval</THRight>
                        <THRight>Geometric return</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.subperiods.map((row) => (
                        <TR key={row.period}>
                          <TD className="text-ink">{row.period}</TD>
                          <TDRight>{row.months}</TDRight>
                          <TDRight>{pct(row.annualized_volatility)}</TDRight>
                          <TDRight className="text-faint">
                            {pct(row.volatility_ci_low)}–{pct(row.volatility_ci_high)}
                          </TDRight>
                          <TDRight>{signedPct(row.annualized_geometric_return)}</TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Deepest drawdowns</CardTitle>
                  <CardDescription>Peak-to-recovery episodes measured on month-end closes.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Peak</TH>
                        <TH>Trough</TH>
                        <THRight>Depth</THRight>
                        <THRight>Recovered</THRight>
                        <THRight>Months</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.tail_events.drawdown_episodes.map((row) => (
                        <TR key={row.peak_date}>
                          <TD className="text-ink">{row.peak_date}</TD>
                          <TD>{row.trough_date}</TD>
                          <TDRight className="text-negative">{pct(row.depth, 1)}</TDRight>
                          <TDRight>{row.recovery_date ?? "open"}</TDRight>
                          <TDRight>{row.months_to_recover ?? "—"}</TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <div>
                <CardTitle>Statistical tests</CardTitle>
                <CardDescription>
                  Raw p-values; a Bonferroni threshold of 0.05/4 = 0.0125 applies across the four pre-specified
                  hypotheses. Tests condition on a single break, and permutation nulls assume exchangeability that
                  volatility clustering violates.
                </CardDescription>
              </div>
              <Badge variant="outline">descriptive, not confirmatory</Badge>
            </CardHeader>
            <CardContent className="p-0">
              <TableWrap>
                <Table>
                  <THead>
                    <tr>
                      <TH>Test</TH>
                      <TH>Detail</TH>
                      <THRight>Statistic</THRight>
                      <THRight>p-value</THRight>
                      <TH>Reading</TH>
                    </tr>
                  </THead>
                  <TBody>
                    {testRows.map((row) => (
                      <TR key={`${row.test}-${row.detail}`}>
                        <TD className="text-ink">{row.test}</TD>
                        <TD className="text-faint">{row.detail}</TD>
                        <TDRight>{num(row.statistic, 3)}</TDRight>
                        <TDRight>{significance(row.p)}</TDRight>
                        <TD className="text-faint">{row.reading}</TD>
                      </TR>
                    ))}
                  </TBody>
                </Table>
              </TableWrap>
            </CardContent>
            <CardContent className="border-t border-line py-3 text-[10px] leading-relaxed text-faint">
              {tests?.volatility_trend.available
                ? `Linear trend in log calendar-year volatility: ${num(tests.volatility_trend.log_volatility_slope_per_year, 6)} per year (${num(tests.volatility_trend.percent_change_per_decade, 2)}% per decade, ${significance(tests.volatility_trend.slope_p_value)}). ${tests.volatility_trend.caveat ?? ""}`
                : "A volatility trend could not be estimated on this window."}
            </CardContent>
          </Card>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Method and limitations</CardTitle>
                <Badge variant="warning">no forecast</Badge>
              </CardHeader>
              <CardContent>
                <NoteList notes={result.notes} />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Snapshot limitations</CardTitle>
                  <CardDescription>
                    Full methodology, robustness checks, and the reproducible script are in the repository.
                  </CardDescription>
                </div>
              </CardHeader>
              <CardContent className="space-y-2 text-[10px] leading-relaxed text-faint">
                <ul className="space-y-1.5">
                  {result.dataset.provenance.known_limitations.map((item) => (
                    <li key={item} className="flex gap-2">
                      <span className="mt-[6px] size-1 shrink-0 bg-faint" aria-hidden />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
                <p className="border-t border-line pt-2">
                  Study script: <span className="font-mono text-muted">research/long_run_volatility.py</span> · report:{" "}
                  <span className="font-mono text-muted">research/outputs/LONG_RUN_VOLATILITY_REPORT.md</span>. Rebuild the
                  snapshot with <span className="font-mono text-muted">backend/scripts/fetch_shiller_data.py</span>.
                </p>
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
