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
import type { AssetList, RiskResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

export default function RiskPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [benchmark, setBenchmark] = useState("QLX-BENCH");
  const [start, setStart] = useState("2015-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [riskFreePct, setRiskFreePct] = useState(2);
  const [corrTickers, setCorrTickers] = useState<string[]>(["QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA", "QLX-ECHO"]);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const risk = useMutation<Record<string, unknown>, RiskResult>("/v1/risk/analyze");
  const assets = assetsQuery.data?.assets ?? [];

  const run = () => {
    void risk.run({
      ticker,
      benchmark,
      start,
      end,
      risk_free: riskFreePct / 100,
      confidences: [0.95, 0.99],
      corr_tickers: corrTickers,
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = risk.data;
  const stats = result?.statistics;
  const summary = result?.summary;

  const equityTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: result.ticker,
          x: result.series.dates,
          y: result.series.equity,
          line: { color: CHART_COLORS.accent, width: 1.6 },
          hovertemplate: "%{x}<br>$%{y:.4f}<extra>asset</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: result.benchmark_ticker,
          x: result.series.dates,
          y: result.series.benchmark_equity,
          line: { color: CHART_COLORS.muted, width: 1.1, dash: "dot" },
          hovertemplate: "%{x}<br>$%{y:.4f}<extra>benchmark</extra>",
        },
      ]
    : [];

  const drawdownTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: result.ticker,
          x: result.series.dates,
          y: result.series.drawdown,
          fill: "tozeroy",
          fillcolor: "rgba(242, 119, 127, 0.12)",
          line: { color: CHART_COLORS.negative, width: 1.2 },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>drawdown</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Benchmark",
          x: result.series.dates,
          y: result.series.benchmark_drawdown,
          line: { color: CHART_COLORS.faint, width: 1, dash: "dot" },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>benchmark</extra>",
        },
      ]
    : [];

  const corrTraces: Data[] = result
    ? [
        {
          type: "heatmap",
          z: result.correlation.matrix,
          x: result.correlation.tickers,
          y: result.correlation.tickers,
          zmin: -1,
          zmax: 1,
          colorscale: [
            [0, "#5a2a30"],
            [0.5, "#0d1624"],
            [1, "#15515c"],
          ],
          text: result.correlation.matrix.map((row) => row.map((value) => value.toFixed(2))),
          texttemplate: "%{text}",
          textfont: { size: 10, color: "#e7eef7" },
          hovertemplate: "%{y} / %{x}<br>ρ = %{z:.3f}<extra></extra>",
          colorbar: { thickness: 8, tickfont: { size: 9 }, outlinewidth: 0, len: 0.8 },
        } as unknown as Data,
      ]
    : [];

  const rollingTrace: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: `${result.rolling_correlation.window}-day rolling correlation`,
          x: result.rolling_correlation.dates,
          y: result.rolling_correlation.values,
          line: { color: CHART_COLORS.violet, width: 1.3 },
          hovertemplate: "%{x}<br>ρ = %{y:.3f}<extra></extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Full-sample mean",
          x: result.rolling_correlation.dates,
          y: result.rolling_correlation.dates.map(() => result.rolling_correlation.mean),
          line: { color: CHART_COLORS.faint, width: 0.8, dash: "dot" },
          hoverinfo: "skip",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 04 · Risk analytics"
        title="Risk Engine"
        description="Annualized Sharpe and Sortino ratios, drawdown geometry, historical Value at Risk and Conditional VaR, CAPM beta/alpha, tracking error, and cross-asset correlations. All statistics are sample estimates over the selected window."
        actions={<Badge variant="outline">historical simulation</Badge>}
      />

      <div className="mb-4 rounded-md border border-line bg-surface px-3 py-2.5">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-6">
          <Field label="Asset" htmlFor="risk-asset" className="lg:col-span-2">
            <AssetSelect id="risk-asset" assets={assets} value={ticker} onChange={setTicker} />
          </Field>
          <Field label="Benchmark" htmlFor="risk-bench">
            <select
              id="risk-bench"
              value={benchmark}
              onChange={(event) => setBenchmark(event.target.value)}
              className="focus-ring h-8 w-full rounded-sm border border-line bg-input px-2 text-xs text-ink"
            >
              {assets.map((asset) => (
                <option key={asset.ticker} value={asset.ticker}>
                  {asset.ticker}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Start" htmlFor="risk-start">
            <Input id="risk-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="End" htmlFor="risk-end">
            <Input id="risk-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
          </Field>
          <Field label="Risk-free (%)" htmlFor="risk-rf">
            <Input id="risk-rf" type="number" min={-10} max={50} step={0.25} value={riskFreePct} onChange={(e) => setRiskFreePct(Number(e.target.value))} />
          </Field>
        </div>
        <div className="mt-2 flex flex-col gap-2 border-t border-line pt-2 sm:flex-row sm:items-center">
          <span className="label-caps shrink-0">Correlation set</span>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {assets
              .filter((asset) => asset.ticker !== benchmark && asset.ticker !== ticker)
              .map((asset) => (
                <CheckboxRow
                  key={asset.ticker}
                  label={asset.ticker}
                  checked={corrTickers.includes(asset.ticker)}
                  onChange={(checked) =>
                    setCorrTickers((current) =>
                      checked ? [...current, asset.ticker] : current.filter((value) => value !== asset.ticker),
                    )
                  }
                />
              ))}
          </div>
          <Button className="sm:ml-auto" onClick={run} disabled={risk.loading || start > end}>
            <Play /> {risk.loading ? "Computing…" : "Run risk report"}
          </Button>
        </div>
      </div>

      {risk.error ? <div className="mb-4"><ErrorBlock message={risk.error} onRetry={run} /></div> : null}
      {risk.loading && !result ? <LoadingBlock label="Computing risk metrics and correlations…" /> : null}

      {result && summary && stats ? (
        <>
          <MetricStrip>
            <Metric label="Sharpe ratio" value={ratio(summary.sharpe_ratio)} sub={`rf ${pct(result.risk_free)}`} />
            <Metric label="Sortino ratio" value={ratio(summary.sortino_ratio)} sub="downside deviation" />
            <Metric label="Max drawdown" value={pct(summary.max_drawdown)} tone="negative" sub={summary.max_drawdown_trough ?? undefined} />
            <Metric label="Historical VaR 95%" value={pct(result.tail_risk[0]?.var_historical)} sub="one-day loss" tone="negative" />
            <Metric label="Historical CVaR 95%" value={pct(result.tail_risk[0]?.cvar_historical)} sub="expected shortfall" tone="negative" />
            <Metric label="Beta" value={ratio(stats.beta)} sub={result.benchmark_ticker} />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Equity and drawdown</CardTitle>
                  <CardDescription>Growth of $1 and underwater curve versus {result.benchmark_ticker}.</CardDescription>
                </div>
                <Badge variant="outline">{summary.observations.toLocaleString()} sessions</Badge>
              </CardHeader>
              <CardContent className="space-y-2 pt-2">
                <Plot
                  data={equityTraces}
                  height={220}
                  ariaLabel="Asset and benchmark equity curves"
                  layout={{
                    yaxis: { title: { text: "Growth of $1", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 52, r: 12, t: 8, b: 28 },
                  }}
                />
                <Plot
                  data={drawdownTraces}
                  height={160}
                  ariaLabel="Asset and benchmark drawdown curves"
                  layout={{
                    yaxis: { tickformat: ".0%", title: { text: "Drawdown", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 52, r: 12, t: 8, b: 26 },
                  }}
                />
              </CardContent>
              <DataProvenance notice={result.data_notice} dataset={result.dataset} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Correlation matrix</CardTitle>
                  <CardDescription>Pearson correlation of aligned daily simple returns.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={corrTraces}
                  height={330}
                  ariaLabel="Correlation matrix heatmap"
                  layout={{
                    margin: { l: 82, r: 10, t: 10, b: 56 },
                    xaxis: { tickangle: -35 },
                    yaxis: { autorange: "reversed" },
                  }}
                />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[10px] text-faint">
                {result.correlation.observations.toLocaleString()} aligned observations. Correlation is unstable and
                conditional on the sample.
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Tail risk</CardTitle>
                  <CardDescription>Historical quantiles; VaR/CVaR shown as positive loss magnitudes.</CardDescription>
                </div>
                <Badge variant="outline">unconditional</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Confidence</TH>
                        <THRight>VaR</THRight>
                        <THRight>CVaR</THRight>
                        <THRight>Bench VaR</THRight>
                        <THRight>Bench CVaR</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.tail_risk.map((row) => (
                        <TR key={row.confidence}>
                          <TD className="text-ink">{pct(row.confidence, 0)}</TD>
                          <TDRight className="text-negative">{pct(row.var_historical)}</TDRight>
                          <TDRight className="text-negative">{pct(row.cvar_historical)}</TDRight>
                          <TDRight>{pct(row.benchmark_var_historical)}</TDRight>
                          <TDRight>{pct(row.benchmark_cvar_historical)}</TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2.5">
                <table className="w-full text-[11px]">
                  <tbody>
                    {[
                      ["Annualized volatility", pct(stats.annualized_volatility)],
                      ["Downside deviation", pct(stats.downside_deviation)],
                      ["Jensen's alpha (ann.)", signedPct(stats.alpha_annualized)],
                      ["Tracking error", pct(stats.tracking_error)],
                      ["Information ratio", ratio(stats.information_ratio)],
                      ["Upside capture", ratio(stats.upside_capture)],
                      ["Downside capture", ratio(stats.downside_capture)],
                      ["Worst session", signedPct(summary.worst_day)],
                      ["Daily win rate", pct(summary.daily_win_rate)],
                    ].map(([label, value]) => (
                      <tr key={label} className="border-b border-line/60 last:border-0">
                        <td className="py-1.5 text-faint">{label}</td>
                        <td className="tnum py-1.5 text-right text-ink">{value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Calendar-year returns</CardTitle>
                <Badge variant="outline">asset / benchmark</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap className="max-h-[430px] overflow-y-auto">
                  <Table>
                    <THead className="sticky top-0 bg-surface">
                      <tr>
                        <TH>Year</TH>
                        <THRight>{result.ticker.replace("QLX-", "")}</THRight>
                        <THRight>Bench</THRight>
                        <THRight>Difference</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.yearly.map((row) => (
                        <TR key={row.year}>
                          <TD className="text-ink">{row.year}</TD>
                          <TDRight className={row.strategy_return >= 0 ? "text-positive" : "text-negative"}>{signedPct(row.strategy_return)}</TDRight>
                          <TDRight className={row.benchmark_return >= 0 ? "text-positive" : "text-negative"}>{signedPct(row.benchmark_return)}</TDRight>
                          <TDRight>{signedPct(row.strategy_return - row.benchmark_return)}</TDRight>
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
                <CardTitle>Rolling correlation</CardTitle>
                <CardDescription>{result.rolling_correlation.window}-session Pearson correlation between {result.ticker} and {result.benchmark_ticker}. Correlation is unstable and rises in many selloffs.</CardDescription>
              </div>
              <Badge variant="outline">{result.rolling_correlation.observations.toLocaleString()} estimates</Badge>
            </CardHeader>
            <CardContent className="pt-2">
              <Plot data={rollingTrace} height={220} ariaLabel="Rolling correlation between asset and benchmark" layout={{ yaxis: { range: [-1, 1], title: { text: "Correlation", font: { size: 10 } } }, xaxis: { type: "date", tickformat: "%Y" }, margin: { l: 52, r: 12, t: 8, b: 26 } }} />
            </CardContent>
            <CardContent className="border-t border-line py-2 text-[9px] text-faint">
              Mean {ratio(result.rolling_correlation.mean, 3)} · minimum {ratio(result.rolling_correlation.min, 3)} · maximum {ratio(result.rolling_correlation.max, 3)}
            </CardContent>
          </Card>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader><div><CardTitle>Parametric tail risk</CardTitle><CardDescription>Normal VaR/CVaR with disclosed sample moments.</CardDescription></div><Badge variant="warning">normal assumption</Badge></CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Conf.</TH><THRight>VaR</THRight><THRight>CVaR</THRight><THRight>10d VaR</THRight></tr></THead><TBody>
                  {result.parametric_tail_risk.rows.map((row) => (<TR key={row.confidence}><TD className="text-ink">{pct(row.confidence, 0)}</TD><TDRight className="text-negative">{pct(row.var_normal)}</TDRight><TDRight className="text-negative">{pct(row.cvar_normal)}</TDRight><TDRight>{pct(row.ten_day_var_normal)}</TDRight></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.parametric_tail_risk.assumption} {result.parametric_tail_risk.ten_day_note}</CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Scenario shocks</CardTitle><CardDescription>Instantaneous linear repricing; no path, volatility response, or liquidity impact.</CardDescription></div></CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Scenario</TH><THRight>Shock</THRight><THRight>Loss / $1</THRight></tr></THead><TBody>
                  {result.scenarios.rows.map((row) => (<TR key={row.scenario}><TD className="text-ink">{row.scenario}</TD><TDRight>{signedPct(row.return_shock)}</TDRight><TDRight className="text-negative">{num(row.loss_per_1_unit, 4)}</TDRight></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.scenarios.method} {result.scenarios.caveats[0]}</CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Historical stress episodes</CardTitle><CardDescription>Benchmark peak-to-trough windows selected ex post; this is not a timing strategy.</CardDescription></div></CardHeader>
              <CardContent className="max-h-[320px] overflow-y-auto p-0">
                <TableWrap><Table><THead className="sticky top-0 bg-surface"><tr><TH>Window</TH><THRight>Bench DD</THRight><THRight>Asset</THRight><THRight>Recovery</THRight></tr></THead><TBody>
                  {result.stress_periods.map((period) => (<TR key={period.peak_date}><TD className="text-ink">{period.peak_date}<div className="text-[9px] text-faint">{period.trough_date}{period.recovery_date ? ` → ${period.recovery_date}` : " · ongoing"}</div></TD><TDRight className="text-negative">{pct(period.benchmark_drawdown)}</TDRight><TDRight className="text-negative">{pct(period.asset_return_peak_to_trough)}</TDRight><TDRight>{period.asset_return_through_recovery == null ? "—" : signedPct(period.asset_return_through_recovery)}</TDRight></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Methodology & limitations</CardTitle>
              <Badge variant="outline">educational use</Badge>
            </CardHeader>
            <CardContent>
              <NoteList notes={result.notes} />
              <p className="mt-3 border-t border-line pt-2 text-[10px] text-faint">
                Maximum drawdown peak: {summary.max_drawdown_peak ?? "—"} · trough: {summary.max_drawdown_trough ?? "—"} ·
                recovery: {summary.max_drawdown_recovery ?? "not recovered in sample"} · duration{" "}
                {num(summary.max_drawdown_duration_days, 0)} calendar days.
              </p>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
