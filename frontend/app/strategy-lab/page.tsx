"use client";

import { Play, ShieldCheck, Sigma } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { num, pct, ratio, signedPct, toneFor } from "@/lib/format";
import type { AssetList, DiagnosticsResult, MultiAssetResult, WalkForwardResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const STRATEGIES = [
  { value: "ma_crossover", label: "MA crossover" },
  { value: "momentum", label: "Time-series momentum" },
  { value: "mean_reversion", label: "Mean reversion" },
  { value: "buy_hold", label: "Buy & hold" },
];

export default function StrategyLabPage() {
  const [tab, setTab] = useState("walk-forward");
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [strategy, setStrategy] = useState("ma_crossover");
  const [start, setStart] = useState("2010-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [trainDays, setTrainDays] = useState(756);
  const [testDays, setTestDays] = useState(252);
  const [embargoDays, setEmbargoDays] = useState(5);
  const [costBps, setCostBps] = useState(10);
  const [simulations, setSimulations] = useState(500);
  const [mode, setMode] = useState("risk_parity");
  const autoRun = useRef(false);

  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const walkForward = useMutation<Record<string, unknown>, WalkForwardResult>("/v1/backtest/walk-forward");
  const diagnostics = useMutation<Record<string, unknown>, DiagnosticsResult>("/v1/backtest/diagnostics");
  const multiAsset = useMutation<Record<string, unknown>, MultiAssetResult>("/v1/backtest/multi-asset");
  const assets = assetsQuery.data?.assets ?? [];

  const base = {
    ticker,
    strategy,
    start,
    end,
    cost_bps: costBps,
    risk_free: 0.02,
  };

  const runWalkForward = () => {
    void walkForward.run({ ...base, train_days: trainDays, test_days: testDays, embargo_days: embargoDays });
  };

  const runDiagnostics = () => {
    void diagnostics.run({ ...base, simulations, block_size: 20, seed: 42, confidence: 0.95 });
  };

  const runMultiAsset = () => {
    const tickers = assets.slice(0, 5).map((asset) => asset.ticker);
    void multiAsset.run({
      tickers: tickers.length >= 2 ? tickers : ["QLX-ALPHA", "QLX-BETA", "QLX-GAMMA", "QLX-DELTA", "QLX-EPSILON"],
      start: "2015-01-01",
      end,
      mode,
      rebalance_days: 63,
      lookback: 126,
      cost_bps: costBps,
      slippage_bps: 5,
      execution_delay: 1,
      max_weight: 0.45,
      initial_capital: 1_000_000,
      risk_free: 0.02,
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    runWalkForward();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const wf = walkForward.data;
  const wfEquity: Data[] = wf
    ? [
        { type: "scatter", mode: "lines", name: "Walk-forward strategy", x: wf.dates, y: wf.equity.strategy, line: { color: CHART_COLORS.accent, width: 1.6 }, hovertemplate: "%{x}<br>%{y:.4f}<extra>strategy</extra>" },
        { type: "scatter", mode: "lines", name: "Buy & hold benchmark", x: wf.dates, y: wf.equity.benchmark, line: { color: CHART_COLORS.muted, width: 1.1, dash: "dot" }, hovertemplate: "%{x}<br>%{y:.4f}<extra>benchmark</extra>" },
      ]
    : [];

  const diag = diagnostics.data;
  const heatmap: Data[] = diag?.sensitivity.heatmap
    ? [
        {
          type: "heatmap",
          x: diag.sensitivity.heatmap.x,
          y: diag.sensitivity.heatmap.y,
          z: diag.sensitivity.heatmap.z,
          colorscale: [
            [0, "#7d2b37"],
            [0.5, "#1d2a3a"],
            [1, "#0f766e"],
          ],
          colorbar: { title: { text: "Sharpe", font: { size: 9 } }, thickness: 8, len: 0.8 },
          hovertemplate: "fast %{x}<br>slow %{y}<br>Sharpe %{z:.3f}<extra></extra>",
        },
      ]
    : [];

  const ma = multiAsset.data;
  const maEquity: Data[] = ma
    ? [
        { type: "scatter", mode: "lines", name: ma.mode_label, x: ma.dates, y: ma.equity.strategy, line: { color: CHART_COLORS.accent, width: 1.5 } },
        { type: "scatter", mode: "lines", name: `${ma.benchmark_ticker} benchmark`, x: ma.dates, y: ma.equity.benchmark, line: { color: CHART_COLORS.muted, width: 1, dash: "dot" } },
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 03 · Validation"
        title="Strategy Laboratory"
        description="Rolling walk-forward selection, purged validation, parameter sensitivity, block-bootstrap intervals, deflated Sharpe, and multi-asset accounting with cash, delay, turnover, and costs. Selection uses training windows only; test windows are never used to choose parameters."
        actions={<Badge variant="accent">selection isolated</Badge>}
      />

      <div className="mb-4 grid grid-cols-2 gap-2 rounded-md border border-line bg-surface p-3 sm:grid-cols-4 lg:grid-cols-8">
        <Field label="Asset" htmlFor="sl-asset" className="col-span-2"><AssetSelect id="sl-asset" assets={assets} value={ticker} onChange={setTicker} /></Field>
        <Field label="Strategy" htmlFor="sl-strategy"><Select id="sl-strategy" value={strategy} onChange={(e) => setStrategy(e.target.value)} options={STRATEGIES} /></Field>
        <Field label="Start" htmlFor="sl-start"><Input id="sl-start" type="date" value={start} onChange={(e) => setStart(e.target.value)} /></Field>
        <Field label="End" htmlFor="sl-end"><Input id="sl-end" type="date" value={end} onChange={(e) => setEnd(e.target.value)} /></Field>
        <Field label="Train days" htmlFor="sl-train"><Input id="sl-train" type="number" min={120} max={2520} value={trainDays} onChange={(e) => setTrainDays(Number(e.target.value))} /></Field>
        <Field label="Test days" htmlFor="sl-test"><Input id="sl-test" type="number" min={40} max={1260} value={testDays} onChange={(e) => setTestDays(Number(e.target.value))} /></Field>
        <Field label="Embargo" htmlFor="sl-embargo" hint="Removed between train/test"><Input id="sl-embargo" type="number" min={0} max={60} value={embargoDays} onChange={(e) => setEmbargoDays(Number(e.target.value))} /></Field>
        <Field label="Cost bps" htmlFor="sl-cost"><Input id="sl-cost" type="number" min={0} max={500} value={costBps} onChange={(e) => setCostBps(Number(e.target.value))} /></Field>
        <Field label="Bootstrap sims" htmlFor="sl-sims"><Input id="sl-sims" type="number" min={10} max={5000} step={50} value={simulations} onChange={(e) => setSimulations(Number(e.target.value))} /></Field>
        <div className="col-span-2 flex items-end gap-2">
          <Button className="flex-1" onClick={() => (tab === "walk-forward" ? runWalkForward() : tab === "diagnostics" ? runDiagnostics() : runMultiAsset())} disabled={walkForward.loading || diagnostics.loading || multiAsset.loading}>
            <Play /> Run {tab === "walk-forward" ? "walk-forward" : tab === "diagnostics" ? "diagnostics" : "portfolio"}
          </Button>
        </div>
      </div>

      <Tabs value={tab} onValueChange={setTab}>
        <TabsList>
          <TabsTrigger value="walk-forward">Walk-forward</TabsTrigger>
          <TabsTrigger value="diagnostics">Sensitivity & bootstrap</TabsTrigger>
          <TabsTrigger value="multi-asset">Multi-asset</TabsTrigger>
        </TabsList>

        <TabsContent value="walk-forward">
          {walkForward.error ? <div className="mb-4"><ErrorBlock message={walkForward.error} onRetry={runWalkForward} /></div> : null}
          {walkForward.loading && !wf ? <LoadingBlock label="Selecting parameters inside each training window and simulating held-out folds…" /> : null}
          {wf ? (
            <>
              <MetricStrip>
                <Metric label="Walk-forward total" value={signedPct(wf.metrics.total_return)} tone={toneFor(wf.metrics.total_return)} sub={`bench ${signedPct(wf.metrics.benchmark?.total_return)}`} />
                <Metric label="CAGR" value={signedPct(wf.metrics.annualized_return)} tone={toneFor(wf.metrics.annualized_return)} sub="held-out folds" />
                <Metric label="Sharpe" value={ratio(wf.metrics.sharpe_ratio)} sub="annualized, net" />
                <Metric label="Max drawdown" value={pct(wf.metrics.max_drawdown)} tone="negative" sub={`${wf.metrics.max_drawdown_duration_days} days`} />
                <Metric label="Folds" value={String(wf.folds.length)} sub={`${wf.parameters.embargo_days}-day embargo`} />
                <Metric label="Coverage" value={pct(wf.coverage.share_of_available_sample, 1)} sub={`${wf.coverage.observations.toLocaleString()} sessions`} />
              </MetricStrip>

              <Card className="mt-4">
                <CardHeader>
                  <div>
                    <CardTitle>Out-of-sample equity path</CardTitle>
                    <CardDescription>Concatenated test folds only. Folds are trained on prior data; parameters are re-selected each fold.</CardDescription>
                  </div>
                  <Badge variant="accent">held-out</Badge>
                </CardHeader>
                <CardContent className="pt-2">
                  <Plot data={wfEquity} height={330} ariaLabel="Walk-forward out-of-sample equity and benchmark" layout={{ yaxis: { title: { text: "Growth of $1", font: { size: 10 } } }, xaxis: { type: "date", tickformat: "%Y" }, margin: { l: 52, r: 12, t: 8, b: 30 } }} />
                </CardContent>
                <DataProvenance notice={wf.data_notice} />
              </Card>

              <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[1.4fr_1fr]">
                <Card>
                  <CardHeader><div><CardTitle>Fold detail</CardTitle><CardDescription>Selection metric is training Sharpe. Test metrics begin after the embargo gap.</CardDescription></div></CardHeader>
                  <CardContent className="max-h-[420px] overflow-y-auto p-0">
                    <TableWrap>
                      <Table>
                        <THead className="sticky top-0 bg-surface"><tr><TH>Fold</TH><TH>Test window</TH><TH>Selected</TH><THRight>Train Sharpe</THRight><THRight>Test return</THRight><THRight>Test Sharpe</THRight><THRight>Test DD</THRight></tr></THead>
                        <TBody>
                          {wf.folds.map((fold) => (
                            <TR key={fold.fold}>
                              <TD className="text-ink">{fold.fold}</TD>
                              <TD className="text-[10px]">{fold.test_start} → {fold.test_end}</TD>
                              <TD className="max-w-[160px] truncate font-mono text-[9px]" title={JSON.stringify(fold.selected_params)}>{Object.entries(fold.selected_params).map(([key, value]) => `${key.replace("_window", "").replace("lookback", "lb")}=${value}`).join(" ")}</TD>
                              <TDRight>{ratio(fold.train_sharpe)}</TDRight>
                              <TDRight className={fold.test_total_return >= 0 ? "text-positive" : "text-negative"}>{signedPct(fold.test_total_return)}</TDRight>
                              <TDRight>{ratio(fold.test_sharpe)}</TDRight>
                              <TDRight className="text-negative">{pct(fold.test_max_drawdown)}</TDRight>
                            </TR>
                          ))}
                        </TBody>
                      </Table>
                    </TableWrap>
                  </CardContent>
                  <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{wf.method}</CardContent>
                </Card>

                <Card>
                  <CardHeader><CardTitle>Selection stability</CardTitle><Badge variant="outline">{wf.parameters.candidate_count} candidates</Badge></CardHeader>
                  <CardContent className="space-y-2">
                    {wf.selection_stability.slice(0, 8).map((row) => (
                      <div key={row.params}>
                        <div className="flex items-center justify-between gap-2 text-[10px]"><span className="truncate font-mono text-muted">{row.params}</span><span className="tnum text-ink">{row.folds_selected}/{wf.folds.length}</span></div>
                        <div className="mt-1 h-1 w-full bg-panel"><div className="h-1 bg-accent" style={{ width: `${Math.max(2, row.share * 100)}%` }} /></div>
                      </div>
                    ))}
                    <div className="border-t border-line pt-2"><NoteList notes={wf.caveats} title="Caveats" /></div>
                  </CardContent>
                </Card>
              </div>
            </>
          ) : null}
        </TabsContent>

        <TabsContent value="diagnostics">
          {diagnostics.error ? <div className="mb-4"><ErrorBlock message={diagnostics.error} onRetry={runDiagnostics} /></div> : null}
          {diagnostics.loading && !diag ? <LoadingBlock label="Evaluating a parameter grid, block bootstrap, and multiple-testing correction…" /> : null}
          {diag ? (
            <>
              <MetricStrip>
                <Metric label="Trials" value={String(diag.sensitivity.trials)} sub="grid configurations" />
                <Metric label="Bootstrap intervals" value={String(diag.bootstrap.simulations)} sub={`${diag.bootstrap.block_size}-day blocks`} />
                <Metric label="P(Sharpe < 0)" value={pct(diag.bootstrap.probability_sharpe_below_zero, 1)} tone="negative" sub={`${pct(diag.bootstrap.confidence, 0)} interval`} />
                <Metric label="PSR" value={pct(diag.deflated_sharpe.probabilistic_sharpe_ratio, 1)} sub="probabilistic Sharpe" />
                <Metric label="Deflated Sharpe" value={ratio(diag.deflated_sharpe.deflated_sharpe_ratio, 3)} sub={`${diag.deflated_sharpe.trials} trials`} />
                <Metric label="Seed" value={String(diag.bootstrap.seed)} sub="reproducible" />
              </MetricStrip>

              <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
                <Card>
                  <CardHeader><div><CardTitle>Parameter sensitivity</CardTitle><CardDescription>Training-window Sharpe across the grid; the selected cell is not an out-of-sample result.</CardDescription></div>{diag.sensitivity.heatmap ? <Badge variant="outline">{diag.sensitivity.heatmap.metric}</Badge> : null}</CardHeader>
                  <CardContent className="pt-2">
                    {diag.sensitivity.heatmap ? (
                      <Plot data={heatmap} height={340} ariaLabel="Parameter sensitivity Sharpe heatmap" layout={{ xaxis: { title: { text: "Fast window", font: { size: 10 } } }, yaxis: { title: { text: "Slow window", font: { size: 10 } } }, margin: { l: 52, r: 54, t: 8, b: 40 } }} />
                    ) : (
                      <div className="px-2 py-10 text-center text-[11px] text-faint">This strategy has no two-dimensional grid.</div>
                    )}
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader><div><CardTitle>Bootstrapped confidence intervals</CardTitle><CardDescription>Circular block bootstrap preserves short-range dependence; paths overlapping the original are not independent evidence.</CardDescription></div></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap>
                      <Table>
                        <THead><tr><TH>Statistic</TH><THRight>Observed</THRight><THRight>Low</THRight><THRight>Median</THRight><THRight>High</THRight></tr></THead>
                        <TBody>
                          {Object.entries(diag.bootstrap.intervals).map(([key, interval]) => (
                            <TR key={key}>
                              <TD className="text-ink">{key.replaceAll("_", " ")}</TD>
                              <TDRight>{ratio(interval.observed, 3)}</TDRight>
                              <TDRight>{ratio(interval.low, 3)}</TDRight>
                              <TDRight>{ratio(interval.median, 3)}</TDRight>
                              <TDRight>{ratio(interval.high, 3)}</TDRight>
                            </TR>
                          ))}
                        </TBody>
                      </Table>
                    </TableWrap>
                  </CardContent>
                  <CardContent className="border-t border-line py-2">
                    <div className="grid grid-cols-2 gap-2 text-[10px]">
                      <div><span className="text-faint">P(negative total return)</span><div className="tnum text-ink">{pct(diag.bootstrap.probability_negative_total_return, 1)}</div></div>
                      <div><span className="text-faint">Method</span><div className="text-ink">{diag.bootstrap.method}</div></div>
                    </div>
                  </CardContent>
                </Card>
              </div>

              <Card className="mt-4">
                <CardHeader><div><CardTitle>Multiple-testing diagnostics</CardTitle><CardDescription>Deflated Sharpe adjusts for the number of configurations tried and non-normal returns.</CardDescription></div><Sigma className="size-4 text-accent" aria-hidden /></CardHeader>
                <CardContent className="grid gap-4 md:grid-cols-2">
                  <div className="grid grid-cols-2 gap-2 text-[10px]">
                    {[
                      ["Annualized Sharpe", ratio(diag.deflated_sharpe.annualized_sharpe)],
                      ["Observed daily", ratio(diag.deflated_sharpe.daily_sharpe, 4)],
                      ["Expected max under null", ratio(diag.deflated_sharpe.expected_max_daily_sharpe_under_null, 4)],
                      ["Observations", diag.deflated_sharpe.observations.toLocaleString()],
                      ["Skewness", ratio(diag.deflated_sharpe.skewness)],
                      ["Kurtosis", ratio(diag.deflated_sharpe.kurtosis)],
                    ].map(([label, value]) => (
                      <div key={label} className="border border-line bg-panel p-2"><div className="text-faint">{label}</div><div className="tnum mt-0.5 text-ink">{value}</div></div>
                    ))}
                  </div>
                  <NoteList notes={[...diag.deflated_sharpe.caveats, ...diag.sensitivity.caveats]} title="Interpretation" />
                </CardContent>
                <CardContent className="border-t border-line py-2"><NoteList notes={diag.bootstrap.caveats} title="Bootstrap caveats" /></CardContent>
              </Card>
            </>
          ) : null}
        </TabsContent>

        <TabsContent value="multi-asset">
          <div className="mb-3 flex flex-wrap items-end gap-2 rounded-md border border-line bg-surface p-3">
            <Field label="Allocation mode" htmlFor="sl-mode" className="w-[230px]">
              <Select id="sl-mode" value={mode} onChange={(e) => setMode(e.target.value)} options={[
                { value: "equal", label: "Equal weight" },
                { value: "inverse_vol", label: "Inverse volatility" },
                { value: "risk_parity", label: "Risk parity" },
                { value: "max_diversification", label: "Max diversification" },
                { value: "momentum", label: "Momentum / cash" },
              ]} />
            </Field>
            <p className="flex-1 text-[10px] leading-relaxed text-faint">Uses the first five available datasets, quarterly rebalancing, a 126-session lookback, 45% max weight, 10 bps cost, 5 bps slippage, and one-bar execution delay.</p>
            <Button onClick={runMultiAsset} disabled={multiAsset.loading}><Play /> Simulate portfolio</Button>
          </div>
          {multiAsset.error ? <div className="mb-4"><ErrorBlock message={multiAsset.error} onRetry={runMultiAsset} /></div> : null}
          {multiAsset.loading && !ma ? <LoadingBlock label="Simulating weights, trades, cash, and costs…" /> : null}
          {!ma && !multiAsset.loading ? <div className="rounded-md border border-dashed border-line bg-surface px-4 py-12 text-center text-[11px] text-faint">Choose an allocation mode and simulate the portfolio.</div> : null}
          {ma ? (
            <>
              <MetricStrip>
                <Metric label="Total return" value={signedPct(ma.metrics.total_return)} tone={toneFor(ma.metrics.total_return)} sub={`bench ${signedPct(ma.metrics.benchmark?.total_return)}`} />
                <Metric label="CAGR" value={signedPct(ma.metrics.annualized_return)} tone={toneFor(ma.metrics.annualized_return)} sub="net of costs" />
                <Metric label="Volatility" value={pct(ma.metrics.annualized_volatility)} sub="annualized" />
                <Metric label="Sharpe" value={ratio(ma.metrics.sharpe_ratio)} sub="net" />
                <Metric label="Max drawdown" value={pct(ma.metrics.max_drawdown)} tone="negative" sub={`${ma.parameters.rebalance_days}-day rebalance`} />
                <Metric label="Cost drag" value={pct(ma.cost_drag_pct_of_initial)} tone="negative" sub={`${ma.trades.length} trades shown`} />
              </MetricStrip>
              <Card className="mt-4">
                <CardHeader><div><CardTitle>{ma.mode_label} vs benchmark</CardTitle><CardDescription>{ma.assets.length} assets · {ma.window.rebalances} rebalances · capital ${num(ma.parameters.initial_capital, 0)}</CardDescription></div><Badge variant="accent">cash accounted</Badge></CardHeader>
                <CardContent className="pt-2"><Plot data={maEquity} height={320} ariaLabel="Multi-asset equity and benchmark" layout={{ yaxis: { title: { text: "Growth of $1", font: { size: 10 } } }, xaxis: { type: "date", tickformat: "%Y" }, margin: { l: 52, r: 12, t: 8, b: 30 } }} /></CardContent>
                <DataProvenance notice={ma.data_notice} />
              </Card>
              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader><CardTitle>Last target vs executed weights</CardTitle><Badge variant="outline">after delay</Badge></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap>
                      <Table>
                        <THead><tr><TH>Asset</TH><TH>Decision</TH><TH>Execution</TH><THRight>Target</THRight><THRight>Cash</THRight><THRight>Turnover</THRight></tr></THead>
                        <TBody>
                          {ma.weights_history.slice(-1).map((row) => (
                            <TR key={row.execution_date}>
                              <TD className="text-ink">portfolio</TD>
                              <TD>{row.decision_date}</TD>
                              <TD>{row.execution_date}</TD>
                              <TD className="max-w-[260px] truncate text-[9px]" title={JSON.stringify(row.weights)}>{Object.entries(row.weights).map(([key, value]) => `${key} ${pct(value, 1)}`).join(" · ")}</TD>
                              <TDRight>{pct(row.cash_weight, 1)}</TDRight>
                              <TDRight>{pct(row.turnover, 1)}</TDRight>
                            </TR>
                          ))}
                        </TBody>
                      </Table>
                    </TableWrap>
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader><CardTitle>Accounting summary</CardTitle><ShieldCheck className="size-4 text-positive" aria-hidden /></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap><Table><TBody>
                      {[
                        ["Observations", ma.window.observations.toLocaleString()],
                        ["Rebalances", String(ma.window.rebalances)],
                        ["Total turnover", ratio(ma.turnover.total, 2)],
                        ["Per rebalance", ratio(ma.turnover.per_rebalance, 2)],
                        ["Annualized turnover", ratio(ma.turnover.annualized, 2)],
                        ["Total cost", num(ma.total_cost, 0)],
                        ["Cost drag / initial", pct(ma.cost_drag_pct_of_initial)],
                        ["Slippage bps", String(ma.parameters.slippage_bps)],
                        ["Execution delay", `${ma.parameters.execution_delay_bars} bar`],
                        ["Max weight", pct(ma.parameters.max_weight, 0)],
                      ].map(([label, value]) => (<TR key={label}><TD className="text-faint">{label}</TD><TDRight className="text-ink">{value}</TDRight></TR>))}
                    </TBody></Table></TableWrap>
                  </CardContent>
                  <CardContent className="border-t border-line py-2"><NoteList notes={ma.assumptions} title="Execution assumptions" /></CardContent>
                </Card>
              </div>
            </>
          ) : null}
        </TabsContent>
      </Tabs>
    </div>
  );
}
