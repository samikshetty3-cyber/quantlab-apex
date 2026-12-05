"use client";

import { Play } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CheckboxRow, Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio } from "@/lib/format";
import type { AssetList, PortfolioResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

export default function PortfolioPage() {
  const [selected, setSelected] = useState<string[]>(["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA"]);
  const [start, setStart] = useState("2015-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [riskFreePct, setRiskFreePct] = useState(2);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const optimize = useMutation<Record<string, unknown>, PortfolioResult>("/v1/portfolio/optimize");
  const assets = (assetsQuery.data?.assets ?? []).filter((asset) => asset.sector !== "Index");

  const run = () => {
    if (selected.length < 2) return;
    void optimize.run({
      tickers: selected,
      start,
      end,
      risk_free: riskFreePct / 100,
      frontier_points: 30,
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = optimize.data;
  const names = result?.assets ?? [];

  const frontierTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "Efficient frontier",
          x: result.frontier.map((point) => point.volatility),
          y: result.frontier.map((point) => point.target_return),
          line: { color: CHART_COLORS.accent, width: 1.6 },
          hovertemplate: "vol %{x:.2%}<br>return %{y:.2%}<extra>frontier</extra>",
        },
        {
          type: "scatter",
          mode: "markers",
          name: "Assets",
          x: result.inputs.annual_volatilities,
          y: result.inputs.expected_annual_returns,
          marker: { color: CHART_COLORS.faint, size: 7, symbol: "diamond" },
          text: names,
          textposition: "top center",
          textfont: { size: 9, color: "#8fa3bb" },
          hovertemplate: "%{text}<br>vol %{x:.2%}<br>return %{y:.2%}<extra></extra>",
        },
        {
          type: "scatter",
          mode: "markers",
          name: "Min variance",
          x: [result.portfolio_stats.min_variance.annual_volatility],
          y: [result.portfolio_stats.min_variance.expected_annual_return],
          marker: { color: CHART_COLORS.positive, size: 10, symbol: "circle" },
          hovertemplate: "min variance<br>vol %{x:.2%}<br>return %{y:.2%}<extra></extra>",
        },
        {
          type: "scatter",
          mode: "markers",
          name: "Max Sharpe",
          x: [result.portfolio_stats.max_sharpe.annual_volatility],
          y: [result.portfolio_stats.max_sharpe.expected_annual_return],
          marker: { color: CHART_COLORS.accent, size: 12, symbol: "star" },
          hovertemplate: "max Sharpe<br>vol %{x:.2%}<br>return %{y:.2%}<extra></extra>",
        },
        {
          type: "scatter",
          mode: "markers",
          name: "Equal weight",
          x: [result.portfolio_stats.equal_weight.annual_volatility],
          y: [result.portfolio_stats.equal_weight.expected_annual_return],
          marker: { color: CHART_COLORS.warning, size: 8, symbol: "square" },
          hovertemplate: "equal weight<br>vol %{x:.2%}<br>return %{y:.2%}<extra></extra>",
        },
      ]
    : [];

  const weightTraces: Data[] = result
    ? [
        {
          type: "bar",
          name: "Min variance",
          x: names,
          y: result.weights.min_variance,
          marker: { color: "rgba(67, 217, 154, 0.65)" },
          hovertemplate: "%{x}<br>%{y:.1%}<extra>min variance</extra>",
        },
        {
          type: "bar",
          name: "Max Sharpe",
          x: names,
          y: result.weights.max_sharpe,
          marker: { color: "rgba(61, 214, 232, 0.7)" },
          hovertemplate: "%{x}<br>%{y:.1%}<extra>max Sharpe</extra>",
        },
      ]
    : [];

  const contributionTraces: Data[] = result
    ? [
        {
          type: "bar",
          x: names,
          y: names.map((name) => result.risk_contributions.variance_pct[name] ?? 0),
          marker: { color: "rgba(61, 214, 232, 0.55)", line: { color: CHART_COLORS.accent, width: 0.4 } },
          hovertemplate: "%{x}<br>%{y:.1%} of variance<extra></extra>",
          name: "Variance contribution",
        },
      ]
    : [];

  const corrTraces: Data[] = result
    ? [
        {
          type: "heatmap",
          z: result.inputs.correlation.matrix,
          x: result.inputs.correlation.tickers,
          y: result.inputs.correlation.tickers,
          zmin: -1,
          zmax: 1,
          colorscale: [
            [0, "#5a2a30"],
            [0.5, "#0d1624"],
            [1, "#15515c"],
          ],
          text: result.inputs.correlation.matrix.map((row) => row.map((value) => value.toFixed(2))),
          texttemplate: "%{text}",
          textfont: { size: 9, color: "#e7eef7" },
          hovertemplate: "%{y} / %{x}<br>ρ = %{z:.3f}<extra></extra>",
          colorbar: { thickness: 7, tickfont: { size: 8 }, outlinewidth: 0, len: 0.75 },
        } as unknown as Data,
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 06 · Portfolio construction"
        title="Portfolio Lab"
        description="Long-only, fully invested mean-variance optimization on sample means and covariance. Compare minimum-variance, maximum-Sharpe, and equal-weight portfolios, inspect the efficient frontier, and decompose variance contributions."
        actions={<Badge variant="warning">educational simulation</Badge>}
      />

      <div className="mb-4 rounded-md border border-line bg-surface px-3 py-2.5">
        <div className="grid grid-cols-1 gap-2 lg:grid-cols-4">
          <Field label="Universe" className="lg:col-span-2">
            <div className="flex flex-wrap gap-x-4 gap-y-1 pt-1">
              {assets.map((asset) => (
                <CheckboxRow
                  key={asset.ticker}
                  label={`${asset.ticker.replace("QLX-", "")} · ${asset.sector}`}
                  checked={selected.includes(asset.ticker)}
                  onChange={(checked) =>
                    setSelected((current) =>
                      checked ? [...current, asset.ticker] : current.filter((ticker) => ticker !== asset.ticker),
                    )
                  }
                />
              ))}
            </div>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="Start" htmlFor="port-start">
              <Input id="port-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
            </Field>
            <Field label="End" htmlFor="port-end">
              <Input id="port-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
            </Field>
          </div>
          <div className="flex items-end gap-2">
            <Field label="Risk-free (%)" htmlFor="port-rf" className="w-24">
              <Input id="port-rf" type="number" min={-10} max={50} step={0.25} value={riskFreePct} onChange={(e) => setRiskFreePct(Number(e.target.value))} />
            </Field>
            <Button className="flex-1" onClick={run} disabled={optimize.loading || selected.length < 2 || start > end}>
              <Play /> {optimize.loading ? "Optimizing…" : "Optimize"}
            </Button>
          </div>
        </div>
        <div className="mt-2 border-t border-line pt-2 text-[10px] text-faint">
          {selected.length} assets selected. Constraints: long-only, fully invested, no leverage. Frontier points are
          optimized at 30 target returns.
        </div>
      </div>

      {optimize.error ? <div className="mb-4"><ErrorBlock message={optimize.error} onRetry={run} /></div> : null}
      {optimize.loading && !result ? <LoadingBlock label="Estimating moments and solving the quadratic program…" /> : null}

      {result ? (
        <>
          <MetricStrip>
            <Metric label="Max-Sharpe return" value={pct(result.portfolio_stats.max_sharpe.expected_annual_return)} sub="expected, arithmetic" />
            <Metric label="Max-Sharpe volatility" value={pct(result.portfolio_stats.max_sharpe.annual_volatility)} />
            <Metric label="Max-Sharpe ratio" value={ratio(result.portfolio_stats.max_sharpe.sharpe_ratio)} tone="accent" />
            <Metric label="Min-variance vol" value={pct(result.portfolio_stats.min_variance.annual_volatility)} />
            <Metric label="Diversification ratio" value={ratio(result.diversification_ratio)} sub="weighted vol / portfolio vol" />
            <Metric label="Window" value={`${result.window.return_observations.toLocaleString()}d`} sub={`${result.window.start} → ${result.window.end}`} />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Efficient frontier</CardTitle>
                  <CardDescription>Target return versus minimized portfolio volatility from the same sample covariance.</CardDescription>
                </div>
                <Badge variant="outline">long-only</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={frontierTraces}
                  height={360}
                  ariaLabel="Efficient frontier with asset, minimum-variance, maximum-Sharpe, and equal-weight points"
                  layout={{
                    xaxis: { tickformat: ".0%", title: { text: "Annualized volatility", font: { size: 10 } } },
                    yaxis: { tickformat: ".0%", title: { text: "Expected annual return", font: { size: 10 } } },
                    margin: { l: 56, r: 12, t: 8, b: 38 },
                  }}
                />
              </CardContent>
              <DataProvenance notice={result.data_notice} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Portfolio weights</CardTitle>
                  <CardDescription>Minimum-variance versus maximum-Sharpe allocations.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={weightTraces}
                  height={360}
                  ariaLabel="Portfolio weights by asset"
                  layout={{
                    barmode: "group",
                    bargap: 0.35,
                    yaxis: { tickformat: ".0%", range: [0, 1], title: { text: "Weight", font: { size: 10 } } },
                    xaxis: { tickangle: -20 },
                    margin: { l: 46, r: 10, t: 8, b: 58 },
                  }}
                />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Allocation & risk contribution</CardTitle>
                  <CardDescription>Variance contributions are computed for the maximum-Sharpe portfolio.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Asset</TH>
                        <THRight>Min var</THRight>
                        <THRight>Max Sharpe</THRight>
                        <THRight>Equal</THRight>
                        <THRight>Var. contrib.</THRight>
                        <THRight>Vol. contrib.</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {names.map((name, index) => (
                        <TR key={name}>
                          <TD className="font-mono text-[10px] text-ink">{name}</TD>
                          <TDRight>{pct(result.weights.min_variance[index], 1)}</TDRight>
                          <TDRight className="text-accent">{pct(result.weights.max_sharpe[index], 1)}</TDRight>
                          <TDRight>{pct(result.weights.equal_weight[index], 1)}</TDRight>
                          <TDRight>{pct(result.risk_contributions.variance_pct[name], 1)}</TDRight>
                          <TDRight>{pct(result.risk_contributions.annualized_volatility_contribution[name], 1)}</TDRight>
                        </TR>
                      ))}
                      <TR className="bg-panel">
                        <TD className="text-faint">Total</TD>
                        <TDRight>100.0%</TDRight>
                        <TDRight>100.0%</TDRight>
                        <TDRight>100.0%</TDRight>
                        <TDRight>{pct(Object.values(result.risk_contributions.variance_pct).reduce((a, b) => a + b, 0), 1)}</TDRight>
                        <TDRight>—</TDRight>
                      </TR>
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2.5">
                <div className="grid grid-cols-3 gap-3 text-[10px]">
                  {Object.entries(result.portfolio_stats).map(([key, stats]) => (
                    <div key={key} className="border border-line bg-input px-2 py-1.5">
                      <div className="label-caps truncate">{key.replace("_", " ")}</div>
                      <div className="tnum mt-1 text-[11px] text-ink">
                        {pct(stats.expected_annual_return)} / {pct(stats.annual_volatility)}
                      </div>
                      <div className="text-faint">return / vol</div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Input correlation</CardTitle>
                  <CardDescription>Pairwise Pearson correlation of aligned daily simple returns.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={corrTraces}
                  height={300}
                  ariaLabel="Correlation heatmap of portfolio assets"
                  layout={{ margin: { l: 92, r: 10, t: 10, b: 60 }, xaxis: { tickangle: -35 }, yaxis: { autorange: "reversed" } }}
                />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[10px] text-faint">
                Sample means and covariances are estimated in-sample. Optimizers are highly sensitive to estimation
                error, especially expected returns. Correlations are not stable through time.
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Risk contribution</CardTitle>
                <Badge variant="outline">max Sharpe</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={contributionTraces}
                  height={240}
                  ariaLabel="Variance contribution by asset"
                  layout={{
                    bargap: 0.45,
                    yaxis: { tickformat: ".0%", title: { text: "Share of variance", font: { size: 10 } } },
                    margin: { l: 52, r: 12, t: 8, b: 40 },
                  }}
                />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[10px] text-faint">
                For long-only portfolios with negative covariances, individual contributions can be negative. Contributions
                always sum to total portfolio variance.
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Assumptions & limitations</CardTitle>
                <Badge variant="warning">not advice</Badge>
              </CardHeader>
              <CardContent>
                <NoteList notes={result.assumptions} title="Optimization assumptions" />
                <div className="mt-3 border-t border-line pt-2 text-[10px] leading-relaxed text-faint">
                  Constraints: long-only, fully invested, max weight 100%, no shorting, no leverage. The frontier is a
                  single-period in-sample construction; it does not model rebalancing costs or taxes.
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card>
              <CardHeader>
                <div><CardTitle>Out-of-sample evaluation</CardTitle><CardDescription>Weights are estimated on the training window and evaluated on later returns without re-optimization.</CardDescription></div>
                <Badge variant={result.out_of_sample.available ? "accent" : "outline"}>{result.out_of_sample.available ? "OOS" : "unavailable"}</Badge>
              </CardHeader>
              <CardContent className="p-0">
                {result.out_of_sample.available && result.out_of_sample.rows ? (
                  <TableWrap><Table><THead><tr><TH>Portfolio</TH><THRight>Train E[r]</THRight><THRight>Test CAGR</THRight><THRight>Test vol</THRight><THRight>Test Sharpe</THRight><THRight>Test DD</THRight></tr></THead><TBody>
                    {result.out_of_sample.rows.map((row) => (<TR key={row.portfolio}><TD className="text-ink">{row.portfolio.replaceAll("_", " ")}</TD><TDRight>{pct(row.train_expected_return)}</TDRight><TDRight className={row.test_annualized_return >= 0 ? "text-positive" : "text-negative"}>{pct(row.test_annualized_return)}</TDRight><TDRight>{pct(row.test_annualized_volatility)}</TDRight><TDRight>{ratio(row.test_sharpe_ratio)}</TDRight><TDRight className="text-negative">{pct(row.test_max_drawdown)}</TDRight></TR>))}
                  </TBody></Table></TableWrap>
                ) : <p className="px-3 py-5 text-[10px] text-faint">{result.out_of_sample.reason ?? "Not enough observations for a chronological split."}</p>}
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.out_of_sample.caveat ?? `${result.out_of_sample.train_observations ?? "—"} train / ${result.out_of_sample.test_observations ?? "—"} test observations.`}</CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div><CardTitle>Expected-return sensitivity</CardTitle><CardDescription>Max-Sharpe weights recomputed as expected returns are scaled uniformly. Small changes can produce large allocation shifts.</CardDescription></div>
                <Badge variant="warning">estimation risk</Badge>
              </CardHeader>
              <CardContent className="max-h-[300px] overflow-y-auto p-0">
                <TableWrap><Table><THead className="sticky top-0 bg-surface"><tr><TH>Scale</TH><THRight>E[r]</THRight><THRight>Vol</THRight><THRight>Sharpe</THRight><TH>Weights</TH></tr></THead><TBody>
                  {result.return_sensitivity.rows.map((row) => (<TR key={row.return_scale}><TD className="text-ink">{row.return_scale.toFixed(2)}×</TD><TDRight>{pct(row.expected_return)}</TDRight><TDRight>{pct(row.annual_volatility)}</TDRight><TDRight>{ratio(row.sharpe_ratio)}</TDRight><TD className="max-w-[150px] truncate text-[9px]" title={row.weights.map((weight, index) => `${names[index]} ${pct(weight, 1)}`).join(" · ")}>{row.weights.map((weight) => pct(weight, 0)).join("/")}</TD></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.return_sensitivity.caveat}</CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div><CardTitle>Correlation clustering</CardTitle><CardDescription>Hierarchical clustering on the sample correlation distance. Cluster labels are descriptive, not recommendations.</CardDescription></div>
                <Badge variant="outline">{new Set(result.clusters.clusters.map((item) => item.cluster)).size} clusters</Badge>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-1.5">
                  {result.clusters.clusters.map((item) => (<span key={item.asset} className="border border-line bg-panel px-1.5 py-1 font-mono text-[9px] text-muted">{item.asset.replace("QLX-", "")} <span className="text-accent">C{item.cluster + 1}</span></span>))}
                </div>
                <div className="border border-line bg-panel p-2 text-[9px] leading-relaxed text-faint">{result.clusters.method}</div>
                <p className="text-[9px] leading-relaxed text-faint">{result.clusters.caveat}</p>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] text-faint">Covariance: {result.covariance_estimate.method}, shrinkage λ = {ratio(result.covariance_estimate.shrinkage_intensity, 4)}.</CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
