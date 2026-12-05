"use client";

import { Play } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CheckboxRow, Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio, signedPct, toneFor } from "@/lib/format";
import type { AssetList, VolatilityResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

export default function VolatilityPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [start, setStart] = useState("2010-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [windows, setWindows] = useState<number[]>([21, 63]);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const volatility = useMutation<Record<string, unknown>, VolatilityResult>("/v1/volatility/analyze");
  const assets = assetsQuery.data?.assets ?? [];

  const run = () => {
    void volatility.run({ ticker, start, end, windows });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = volatility.data;
  const toggleWindow = (window: number) => {
    setWindows((current) =>
      current.includes(window)
        ? current.length > 1
          ? current.filter((value) => value !== window)
          : current
        : [...current, window].sort((a, b) => a - b),
    );
  };

  const rollingTraces: Data[] = result
    ? [
        ...Object.entries(result.rolling_payload.rolling).map(([window, values], index) => ({
          type: "scatter" as const,
          mode: "lines" as const,
          name: `${window}-day`,
          x: result.rolling_payload.dates,
          y: values,
          line: { color: index === 0 ? CHART_COLORS.accent : CHART_COLORS.warning, width: 1.1 },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>" + window + "d</extra>",
        })),
        ...(result.rolling_payload.ewma?.values
          ? [
              {
                type: "scatter" as const,
                mode: "lines" as const,
                name: `EWMA λ=${result.rolling_payload.ewma.decay}`,
                x: result.rolling_payload.dates,
                y: result.rolling_payload.ewma.values,
                line: { color: CHART_COLORS.violet, width: 1, dash: "dot" as const },
                hovertemplate: "%{x}<br>%{y:.2%}<extra>EWMA</extra>",
              },
            ]
          : []),
      ]
    : [];

  const acfTraces: Data[] = result?.autocorrelation.available && result.autocorrelation.rows
    ? [
        { type: "bar", name: "Returns", x: result.autocorrelation.rows.map((row) => row.lag), y: result.autocorrelation.rows.map((row) => row.return_acf), marker: { color: CHART_COLORS.muted }, hovertemplate: "lag %{x}<br>ACF %{y:.3f}<extra>returns</extra>" },
        { type: "bar", name: "Squared returns", x: result.autocorrelation.rows.map((row) => row.lag), y: result.autocorrelation.rows.map((row) => row.squared_return_acf), marker: { color: CHART_COLORS.accent }, hovertemplate: "lag %{x}<br>ACF %{y:.3f}<extra>squared</extra>" },
      ]
    : [];

  const distributionTraces: Data[] = result
    ? [
        {
          type: "bar",
          name: "Observed",
          x: result.distribution.bin_centers,
          y: result.distribution.counts,
          marker: { color: "rgba(61, 214, 232, 0.55)", line: { color: CHART_COLORS.accent, width: 0.4 } },
          hovertemplate: "log return %{x:.3f}<br>%{y} days<extra></extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Normal reference",
          x: result.distribution.bin_centers,
          y: result.distribution.normal_expected,
          line: { color: CHART_COLORS.negative, width: 1.4, dash: "dot" },
          hovertemplate: "log return %{x:.3f}<br>expected %{y:.1f}<extra></extra>",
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
          marker: { color: "rgba(61, 214, 232, 0.45)", line: { color: CHART_COLORS.accent, width: 0.5 } },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>vol</extra>",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 03 · Volatility analytics"
        title="Volatility Lab"
        description="Rolling and exponentially weighted volatility, Parkinson and Garman-Klass range estimators, return distributions, regimes, autocorrelation, decade comparisons, GARCH/GJR/EGARCH comparison, and fixed-parameter out-of-sample forecast scoring on daily log returns."
        actions={<Badge variant="outline">log returns · √252</Badge>}
      />

      <div className="mb-4 flex flex-col gap-2 rounded-md border border-line bg-surface px-3 py-2.5 lg:flex-row lg:items-end">
        <Field label="Asset" htmlFor="vol-asset" className="lg:w-[280px]">
          <AssetSelect id="vol-asset" assets={assets} value={ticker} onChange={setTicker} />
        </Field>
        <Field label="Start" htmlFor="vol-start" className="lg:w-[150px]">
          <Input id="vol-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
        </Field>
        <Field label="End" htmlFor="vol-end" className="lg:w-[150px]">
          <Input id="vol-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
        </Field>
        <Field label="Rolling windows" className="lg:w-[220px]">
          <div className="flex h-8 items-center gap-3">
            {[21, 63, 126].map((window) => (
              <CheckboxRow key={window} label={`${window}d`} checked={windows.includes(window)} onChange={() => toggleWindow(window)} />
            ))}
          </div>
        </Field>
        <Button className="lg:ml-auto" onClick={run} disabled={volatility.loading || start > end}>
          <Play /> {volatility.loading ? "Computing…" : "Run analysis"}
        </Button>
      </div>

      {volatility.error ? <div className="mb-4"><ErrorBlock message={volatility.error} onRetry={run} /></div> : null}
      {volatility.loading && !result ? <LoadingBlock label="Estimating volatility, tails, regimes, and GARCH…" /> : null}

      {result ? (
        <>
          <MetricStrip>
            <Metric label="Annualized volatility" value={pct(result.summary.annualized_volatility)} sub="full sample" />
            <Metric label="Current 21d vol" value={result.windows["21"] ? pct(result.windows["21"].annualized_current) : "—"} sub={result.windows["21"] ? "latest rolling" : "window not selected"} />
            <Metric label="Skewness" value={ratio(result.summary.skewness)} sub="log returns" />
            <Metric label="Excess kurtosis" value={ratio(result.summary.excess_kurtosis)} sub="normal = 0" />
            <Metric label="Historical VaR 95%" value={pct(result.summary.var_95)} sub="one-day loss" tone="negative" />
            <Metric label="EWMA vol" value={result.ewma.current_annualized == null ? "—" : pct(result.ewma.current_annualized)} sub={`λ = ${result.ewma.decay}`} />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Rolling annualized volatility</CardTitle>
                  <CardDescription>Sample standard deviation of daily log returns × √252 over each window.</CardDescription>
                </div>
                <Badge variant="outline">{result.ticker}</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={rollingTraces}
                  height={300}
                  ariaLabel="Rolling annualized volatility by window"
                  layout={{
                    yaxis: { tickformat: ".0%", title: { text: "Annualized volatility", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 56, r: 12, t: 8, b: 30 },
                  }}
                />
              </CardContent>
              <DataProvenance notice={result.data_notice} dataset={result.dataset} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Daily log-return distribution</CardTitle>
                  <CardDescription>Observed histogram versus a fitted normal reference.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={distributionTraces}
                  height={300}
                  ariaLabel="Histogram of daily log returns with normal reference"
                  layout={{
                    bargap: 0.05,
                    xaxis: { title: { text: "Daily log return", font: { size: 10 } }, tickformat: ".1%" },
                    yaxis: { title: { text: "Sessions", font: { size: 10 } } },
                    margin: { l: 42, r: 10, t: 8, b: 34 },
                  }}
                />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card>
              <CardHeader><div><CardTitle>Estimator comparison</CardTitle><CardDescription>Close-to-close versus OHLC range estimators. Range estimators are more efficient when highs and lows are reliable, but sensitive to quote noise and overnight gaps.</CardDescription></div><Badge variant={result.range_estimators.available ? "accent" : "outline"}>{result.range_estimators.available ? "OHLC" : "unavailable"}</Badge></CardHeader>
              <CardContent className="p-0">
                {result.range_estimators.available ? (
                  <TableWrap><Table><THead><tr><TH>Window</TH><THRight>Parkinson</THRight><THRight>GK</THRight><THRight>Close</THRight></tr></THead><TBody>
                    {result.range_estimators.rows.map((row) => (<TR key={row.window}><TD className="text-ink">{row.window}d</TD><TDRight>{pct(row.parkinson_current)}</TDRight><TDRight>{pct(row.garman_klass_current)}</TDRight><TDRight>{pct(row.close_to_close_current)}</TDRight></TR>))}
                  </TBody></Table></TableWrap>
                ) : <p className="px-3 py-6 text-[10px] text-faint">{result.range_estimators.reason}</p>}
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">Current annualized values. EWMA current {pct(result.ewma.current_annualized)} · mean {pct(result.ewma.mean_annualized)}. {result.ewma.definition}</CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Return autocorrelation</CardTitle><CardDescription>Sample ACF with Ljung-Box tests. Near-zero return ACF with positive squared-return ACF is volatility clustering.</CardDescription></div></CardHeader>
              <CardContent className="pt-2">
                {result.autocorrelation.available ? (
                  <><Plot data={acfTraces} height={210} ariaLabel="Autocorrelation of returns and squared returns" layout={{ barmode: "group", bargap: 0.25, xaxis: { title: { text: "Lag", font: { size: 10 } } }, yaxis: { title: { text: "ACF", font: { size: 10 } }, range: [-0.2, 0.4] }, margin: { l: 42, r: 10, t: 8, b: 30 } }} />
                  <div className="mt-1 border-t border-line pt-2 text-[9px] leading-relaxed text-faint">{result.autocorrelation.note} {result.autocorrelation.ljung_box_squared_returns?.[0] ? `Ljung-Box (lag ${result.autocorrelation.ljung_box_squared_returns[0].lag}) squared-return p = ${num(result.autocorrelation.ljung_box_squared_returns[0].p_value, 4)}.` : ""}</div></>
                ) : <p className="px-1 py-6 text-[10px] text-faint">{result.autocorrelation.reason}</p>}
              </CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Forecast evaluation</CardTitle><CardDescription>One-step variance forecasts on a chronological holdout with parameters frozen at the split. Scored by MSE and QLIKE; skill is relative to a constant-variance forecast.</CardDescription></div><Badge variant={result.forecast_evaluation.available ? "accent" : "outline"}>{result.forecast_evaluation.available ? "holdout" : "n/a"}</Badge></CardHeader>
              <CardContent>
                {result.forecast_evaluation.available ? (
                  <div className="space-y-2">
                    <div className="grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4">
                      <div className="border border-line bg-panel p-2"><div className="text-faint">Model MSE</div><div className="tnum mt-1 text-ink">{num(result.forecast_evaluation.mse, 8)}</div></div>
                      <div className="border border-line bg-panel p-2"><div className="text-faint">Model QLIKE</div><div className="tnum mt-1 text-ink">{num(result.forecast_evaluation.qlike, 5)}</div></div>
                      <div className="border border-line bg-panel p-2"><div className="text-faint">MSE skill</div><div className="tnum mt-1 text-ink">{pct(result.forecast_evaluation.mse_skill_vs_constant, 1)}</div></div>
                      <div className="border border-line bg-panel p-2"><div className="text-faint">QLIKE skill</div><div className="tnum mt-1 text-ink">{pct(result.forecast_evaluation.qlike_skill_vs_constant, 1)}</div></div>
                    </div>
                    <p className="text-[9px] leading-relaxed text-faint">{result.forecast_evaluation.note} Model: {result.forecast_evaluation.model}. Test observations: {result.forecast_evaluation.test_observations}.</p>
                  </div>
                ) : <p className="text-[10px] leading-relaxed text-faint">{result.forecast_evaluation.reason}</p>}
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Volatility regime analysis</CardTitle>
                  <CardDescription>{result.regimes.method ?? result.regimes.reason}</CardDescription>
                </div>
                {result.regimes.thresholds ? (
                  <Badge variant="outline">
                    terciles {pct(result.regimes.thresholds.low_upper, 1)} / {pct(result.regimes.thresholds.mid_upper, 1)}
                  </Badge>
                ) : null}
              </CardHeader>
              <CardContent className="p-0">
                {result.regimes.available ? (
                  <TableWrap>
                    <Table>
                      <THead>
                        <tr>
                          <TH>Regime</TH>
                          <THRight>Days</THRight>
                          <THRight>Share</THRight>
                          <THRight>Realized vol</THRight>
                          <THRight>Mean daily</THRight>
                          <THRight>Worst</THRight>
                        </tr>
                      </THead>
                      <TBody>
                        {(result.regimes.rows ?? []).map((row) => (
                          <TR key={row.regime}>
                            <TD className="capitalize text-ink">{row.regime}</TD>
                            <TDRight>{row.days}</TDRight>
                            <TDRight>{pct(row.share, 1)}</TDRight>
                            <TDRight>{pct(row.average_annualized_vol)}</TDRight>
                            <TDRight>{signedPct(row.mean_daily_log_return, 3)}</TDRight>
                            <TDRight className="text-negative">{signedPct(row.worst_day)}</TDRight>
                          </TR>
                        ))}
                      </TBody>
                    </Table>
                  </TableWrap>
                ) : (
                  <div className="p-4 text-[11px] text-faint">{result.regimes.reason}</div>
                )}
              </CardContent>
              <CardContent className="border-t border-line py-2.5 text-[10px] leading-relaxed text-faint">
                Regimes are relative (in-sample terciles), not ex-ante predictions. Classification thresholds are computed
                from the same sample being described.
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Extreme-return frequency</CardTitle>
                  <CardDescription>Absolute daily log returns beyond k sample standard deviations.</CardDescription>
                </div>
                <Badge variant="outline">σ = {pct(result.extremes.daily_sigma, 3)}</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Threshold</TH>
                        <THRight>Observed</THRight>
                        <THRight>Normal expectation</THRight>
                        <THRight>Per year</THRight>
                        <THRight>Share</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.extremes.rows.map((row) => (
                        <TR key={row.threshold_sigma}>
                          <TD className="text-ink">|r| &gt; {row.threshold_sigma}σ</TD>
                          <TDRight>{row.observed_count}</TDRight>
                          <TDRight>{num(row.expected_normal_count, 1)}</TDRight>
                          <TDRight>{num(row.observed_per_year, 1)}</TDRight>
                          <TDRight>{pct(row.observed_share, 2)}</TDRight>
                        </TR>
                      ))}
                      <TR>
                        <TD className="text-ink">|r| ≥ 5%</TD>
                        <TDRight>{result.extremes.absolute_5pct_count}</TDRight>
                        <TDRight>—</TDRight>
                        <TDRight>—</TDRight>
                        <TDRight>{pct(result.extremes.absolute_5pct_share, 2)}</TDRight>
                      </TR>
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2.5 text-[10px] leading-relaxed text-faint">
                More observed extremes than the normal expectation indicate fat tails. Counts are descriptive, not a
                formal goodness-of-fit test.
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Decade comparison</CardTitle>
                  <CardDescription>Within-decade dispersion and tail behavior of daily log returns.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Decade</TH>
                        <THRight>Sessions</THRight>
                        <THRight>Ann. vol</THRight>
                        <THRight>Mean ann.</THRight>
                        <THRight>Skew</THRight>
                        <THRight>Ex. kurt</THRight>
                        <THRight>Worst</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.decades.map((row) => (
                        <TR key={row.decade}>
                          <TD className="text-ink">{row.decade}</TD>
                          <TDRight>{row.observations}</TDRight>
                          <TDRight>{pct(row.annualized_volatility)}</TDRight>
                          <TDRight>{signedPct(row.annualized_mean_return)}</TDRight>
                          <TDRight>{ratio(row.skewness)}</TDRight>
                          <TDRight>{ratio(row.excess_kurtosis)}</TDRight>
                          <TDRight className="text-negative">{signedPct(row.worst_day)}</TDRight>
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
                  <CardTitle>GARCH(1,1) estimate</CardTitle>
                  <CardDescription>Constant mean, Gaussian innovations, fit to percent log returns.</CardDescription>
                </div>
                <Badge variant={result.garch.available ? "positive" : "warning"}>
                  {result.garch.available ? "estimated" : "unavailable"}
                </Badge>
              </CardHeader>
              <CardContent>
                {result.garch.available ? (
                  <div className="space-y-3">
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-[11px]">
                      {[
                        ["ω (%²/day)", num(result.garch.omega_percent_squared, 4)],
                        ["α (ARCH)", num(result.garch.alpha, 4)],
                        ["β (GARCH)", num(result.garch.beta, 4)],
                        ["Persistence α+β", num(result.garch.persistence, 4)],
                        ["Half-life (days)", num(result.garch.half_life_days, 1)],
                        ["Last conditional vol", pct(result.garch.last_conditional_annualized_volatility)],
                        [`${result.garch.forecast_horizon_days}-day forecast vol`, pct(result.garch.forecast_average_annualized_volatility)],
                        ["Unconditional vol", pct(result.garch.unconditional_annualized_volatility)],
                        ["AIC", num(result.garch.aic, 2)],
                        ["BIC", num(result.garch.bic, 2)],
                        ["Observations", num(result.garch.observations, 0)],
                      ].map(([label, value]) => (
                        <div key={label} className="flex items-baseline justify-between gap-2 border-b border-line/60 py-1">
                          <span className="text-faint">{label}</span>
                          <span className="tnum text-ink">{value}</span>
                        </div>
                      ))}
                    </div>
                    <ul className="space-y-1">
                      {(result.garch.caveats ?? []).map((caveat) => (
                        <li key={caveat} className="flex gap-2 text-[10px] leading-relaxed text-faint">
                          <span className="mt-[5px] size-1 shrink-0 bg-faint" aria-hidden />
                          {caveat}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : (
                  <div className="space-y-2 text-[11px] leading-relaxed text-muted">
                    <p>{result.garch.reason}</p>
                    <p className="text-faint">GARCH is optional: the page remains fully functional without it.</p>
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <div><CardTitle>GARCH-family comparison</CardTitle><CardDescription>GARCH, GJR-GARCH, and EGARCH fit by maximum likelihood. Lower AIC/BIC is preferred on the same sample; the asymmetry term γ captures leverage effects.</CardDescription></div>
              <Badge variant="outline">{result.garch_family.best_by_aic ? `best ${result.garch_family.best_by_aic}` : "not estimated"}</Badge>
            </CardHeader>
            <CardContent className="p-0">
              {result.garch_family.available ? (
                <TableWrap><Table><THead><tr><TH>Model</TH><THRight>AIC</THRight><THRight>BIC</THRight><THRight>Persistence</THRight><THRight>Asymmetry γ</THRight><TH>Status</TH></tr></THead><TBody>
                  {result.garch_family.models.map((model) => (<TR key={model.model ?? "unavailable"}><TD className="text-ink">{model.model ?? "—"}</TD><TDRight>{num(model.aic, 2)}</TDRight><TDRight>{num(model.bic, 2)}</TDRight><TDRight>{ratio(model.persistence, 4)}</TDRight><TDRight>{ratio(model.gamma, 4)}</TDRight><TD className={model.available ? "text-positive" : "text-faint"}>{model.available ? "estimated" : model.reason}</TD></TR>))}
                </TBody></Table></TableWrap>
              ) : <p className="px-4 py-6 text-[10px] text-faint">{result.garch_family.reason}</p>}
            </CardContent>
            <CardContent className="border-t border-line py-2"><NoteList notes={result.garch_family.caveats ?? [result.garch_family.note ?? ""]} title="GARCH caveats" /></CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Decade volatility profile</CardTitle>
              <Badge variant="outline">annualized</Badge>
            </CardHeader>
            <CardContent className="pt-2">
              <Plot
                data={decadeTraces}
                height={220}
                ariaLabel="Annualized volatility by decade"
                layout={{
                  bargap: 0.45,
                  yaxis: { tickformat: ".0%", title: { text: "Volatility", font: { size: 10 } } },
                  xaxis: { title: { text: "Calendar decade", font: { size: 10 } } },
                  margin: { l: 50, r: 12, t: 8, b: 34 },
                }}
              />
            </CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Methodology & limitations</CardTitle>
            </CardHeader>
            <CardContent>
              <NoteList notes={[...result.notes, ...result.data_notice.disclaimer.split(". ").filter(Boolean).map((s) => (s.endsWith(".") ? s : `${s}.`))]} />
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
