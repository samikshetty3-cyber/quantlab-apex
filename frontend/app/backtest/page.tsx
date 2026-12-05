"use client";

import { Play, RotateCcw } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, PageHeader } from "@/components/analysis";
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
import type { AssetList, BacktestResult, StrategyCatalogue } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const fallbackStrategies = [
  { id: "buy_hold", label: "Buy & hold" },
  { id: "ma_crossover", label: "Moving-average crossover" },
  { id: "momentum", label: "Time-series momentum" },
  { id: "mean_reversion", label: "Mean reversion" },
];

interface FormState {
  ticker: string;
  strategy: string;
  start: string;
  end: string;
  fastWindow: number;
  slowWindow: number;
  lookback: number;
  maWindow: number;
  entryZ: number;
  exitZ: number;
  costBps: number;
  riskFreePct: number;
}

const initialForm: FormState = {
  ticker: "QLX-ALPHA",
  strategy: "ma_crossover",
  start: "2015-01-01",
  end: "2024-12-31",
  fastWindow: 20,
  slowWindow: 100,
  lookback: 126,
  maWindow: 20,
  entryZ: 1,
  exitZ: 0,
  costBps: 10,
  riskFreePct: 2,
};

export default function BacktestPage() {
  const [form, setForm] = useState<FormState>(initialForm);
  const [tab, setTab] = useState("equity");
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const catalogue = useApi<StrategyCatalogue>("/v1/backtest/strategies");
  const backtest = useMutation<Record<string, unknown>, BacktestResult>("/v1/backtest/run");
  const assets = assetsQuery.data?.assets ?? [];

  const update = <K extends keyof FormState>(key: K, value: FormState[K]) =>
    setForm((current) => ({ ...current, [key]: value }));

  const run = () => {
    void backtest.run({
      ticker: form.ticker,
      strategy: form.strategy,
      start: form.start,
      end: form.end,
      fast_window: form.fastWindow,
      slow_window: form.slowWindow,
      lookback: form.lookback,
      ma_window: form.maWindow,
      entry_z: form.entryZ,
      exit_z: form.exitZ,
      cost_bps: form.costBps,
      risk_free: form.riskFreePct / 100,
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = backtest.data;
  const metrics = result?.metrics;
  const strategyInfo = catalogue.data?.strategies.find((item) => item.id === form.strategy);

  const equityTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: `${result.strategy_label} (net)`,
          x: result.dates,
          y: result.equity.strategy,
          line: { color: CHART_COLORS.accent, width: 1.7 },
          hovertemplate: "%{x}<br>$%{y:.4f}<extra>strategy</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: `${result.benchmark_ticker} (buy & hold)`,
          x: result.dates,
          y: result.equity.benchmark,
          line: { color: CHART_COLORS.muted, width: 1.2, dash: "dot" },
          hovertemplate: "%{x}<br>$%{y:.4f}<extra>benchmark</extra>",
        },
      ]
    : [];

  const drawdownTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "Strategy drawdown",
          x: result.dates,
          y: result.drawdown.strategy,
          line: { color: CHART_COLORS.negative, width: 1.2 },
          fill: "tozeroy",
          fillcolor: "rgba(242, 119, 127, 0.13)",
          hovertemplate: "%{x}<br>%{y:.2%}<extra>strategy</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Benchmark drawdown",
          x: result.dates,
          y: result.drawdown.benchmark,
          line: { color: CHART_COLORS.faint, width: 1, dash: "dot" },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>benchmark</extra>",
        },
      ]
    : [];

  const priceTraces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: result.ticker,
          x: result.dates,
          y: result.close,
          line: { color: CHART_COLORS.muted, width: 1.1 },
          hovertemplate: "%{x}<br>%{y:.2f}<extra>close</extra>",
        },
        ...(result.indicators.fast_ma
          ? [
              {
                type: "scatter" as const,
                mode: "lines" as const,
                name: `Fast MA (${result.params.fast_window})`,
                x: result.dates,
                y: result.indicators.fast_ma,
                line: { color: CHART_COLORS.accent, width: 1 },
                hovertemplate: "%{x}<br>%{y:.2f}<extra>fast</extra>",
              },
            ]
          : []),
        ...(result.indicators.slow_ma
          ? [
              {
                type: "scatter" as const,
                mode: "lines" as const,
                name: `Slow MA (${result.params.slow_window})`,
                x: result.dates,
                y: result.indicators.slow_ma,
                line: { color: CHART_COLORS.warning, width: 1 },
                hovertemplate: "%{x}<br>%{y:.2f}<extra>slow</extra>",
              },
            ]
          : []),
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 02 · Strategy simulation"
        title="Backtesting Engine"
        description="Long-only, close-to-close strategy simulation with transaction costs, a buy-and-hold benchmark, equity and drawdown curves, and full trade accounting. Signals are lagged one bar to prevent look-ahead bias."
        actions={<Badge variant="outline">look-ahead controlled</Badge>}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_1fr]">
        <Card className="h-fit xl:sticky xl:top-16">
          <CardHeader>
            <CardTitle>Configuration</CardTitle>
            <Badge variant="outline">single asset</Badge>
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Asset" htmlFor="bt-asset">
              <AssetSelect id="bt-asset" assets={assets} value={form.ticker} onChange={(ticker) => update("ticker", ticker)} />
            </Field>
            <Field label="Strategy" htmlFor="bt-strategy" hint={strategyInfo?.description}>
              <Select
                id="bt-strategy"
                value={form.strategy}
                onChange={(event) => update("strategy", event.target.value)}
                options={(catalogue.data?.strategies ?? fallbackStrategies).map((item) => ({
                  value: item.id,
                  label: item.label,
                }))}
              />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Start" htmlFor="bt-start">
                <Input id="bt-start" type="date" value={form.start} max={form.end} onChange={(e) => update("start", e.target.value)} />
              </Field>
              <Field label="End" htmlFor="bt-end">
                <Input id="bt-end" type="date" value={form.end} min={form.start} onChange={(e) => update("end", e.target.value)} />
              </Field>
            </div>

            {form.strategy === "ma_crossover" ? (
              <div className="grid grid-cols-2 gap-2">
                <Field label="Fast window" htmlFor="bt-fast">
                  <Input id="bt-fast" type="number" min={2} max={500} value={form.fastWindow} onChange={(e) => update("fastWindow", Number(e.target.value))} />
                </Field>
                <Field label="Slow window" htmlFor="bt-slow">
                  <Input id="bt-slow" type="number" min={3} max={500} value={form.slowWindow} onChange={(e) => update("slowWindow", Number(e.target.value))} />
                </Field>
              </div>
            ) : null}

            {form.strategy === "momentum" ? (
              <Field label="Lookback (sessions)" htmlFor="bt-lookback" hint="Trailing return must be positive to hold.">
                <Input id="bt-lookback" type="number" min={2} max={500} value={form.lookback} onChange={(e) => update("lookback", Number(e.target.value))} />
              </Field>
            ) : null}

            {form.strategy === "mean_reversion" ? (
              <div className="grid grid-cols-3 gap-2">
                <Field label="Window" htmlFor="bt-ma">
                  <Input id="bt-ma" type="number" min={5} max={250} value={form.maWindow} onChange={(e) => update("maWindow", Number(e.target.value))} />
                </Field>
                <Field label="Entry z" htmlFor="bt-entry">
                  <Input id="bt-entry" type="number" step="0.1" min={0.1} max={5} value={form.entryZ} onChange={(e) => update("entryZ", Number(e.target.value))} />
                </Field>
                <Field label="Exit z" htmlFor="bt-exit">
                  <Input id="bt-exit" type="number" step="0.1" min={-5} max={5} value={form.exitZ} onChange={(e) => update("exitZ", Number(e.target.value))} />
                </Field>
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-2 border-t border-line pt-3">
              <Field label="Cost (bps)" htmlFor="bt-cost" hint="Per unit turnover">
                <Input id="bt-cost" type="number" min={0} max={500} step={1} value={form.costBps} onChange={(e) => update("costBps", Number(e.target.value))} />
              </Field>
              <Field label="Risk-free (%)" htmlFor="bt-rf" hint="Annualized">
                <Input id="bt-rf" type="number" min={-10} max={50} step={0.25} value={form.riskFreePct} onChange={(e) => update("riskFreePct", Number(e.target.value))} />
              </Field>
            </div>

            <div className="flex gap-2 border-t border-line pt-3">
              <Button className="flex-1" onClick={run} disabled={backtest.loading || form.start > form.end}>
                <Play /> {backtest.loading ? "Running…" : "Run backtest"}
              </Button>
              <Button variant="outline" size="icon" onClick={() => setForm(initialForm)} aria-label="Reset parameters">
                <RotateCcw />
              </Button>
            </div>
            <p className="text-[10px] leading-relaxed text-faint">
              Execution at the close of the bar where the position changes. No intraday fills, dividends, taxes, or
              market impact. Results are in-sample.
            </p>
          </CardContent>
        </Card>

        <div className="min-w-0">
          {backtest.error ? <div className="mb-4"><ErrorBlock message={backtest.error} onRetry={run} /></div> : null}
          {backtest.loading && !result ? <LoadingBlock label="Simulating strategy and computing performance…" /> : null}

          {result && metrics ? (
            <>
              <div className="mb-3 flex flex-wrap items-center gap-2 rounded-md border border-line bg-surface px-3 py-2 text-[11px]">
                <span className="font-mono text-[10px] text-accent">{result.ticker}</span>
                <span className="text-faint">/</span>
                <span className="text-ink">{result.strategy_label}</span>
                <Badge variant="accent">{result.num_trades} round trips</Badge>
                <Badge variant="outline">{result.dataset.observations.toLocaleString()} sessions</Badge>
                <Badge variant="outline">{(result.params.cost_bps ?? 0).toFixed(0)} bps cost</Badge>
                {result.cost_drag_annualized > 0 ? <Badge variant="warning">cost drag {pct(result.cost_drag_annualized)}/yr</Badge> : null}
                <span className="ml-auto hidden text-[10px] text-faint sm:inline">
                  {result.dataset.start} → {result.dataset.end}
                </span>
              </div>

              <MetricStrip>
                <Metric label="Total return" value={signedPct(metrics.total_return)} tone={toneFor(metrics.total_return)} sub={`bench ${signedPct(metrics.benchmark?.total_return)}`} />
                <Metric label="CAGR" value={signedPct(metrics.annualized_return)} tone={toneFor(metrics.annualized_return)} sub="geometric" />
                <Metric label="Volatility" value={pct(metrics.annualized_volatility)} sub="annualized" />
                <Metric label="Sharpe" value={ratio(metrics.sharpe_ratio)} sub={`rf ${pct(result.params.risk_free, 2)}`} />
                <Metric label="Max drawdown" value={pct(metrics.max_drawdown)} tone="negative" sub={`${result.metrics.max_drawdown_duration_days} days`} />
                <Metric label="Exposure" value={pct(result.exposure, 1)} sub={`${result.num_trades} trades`} />
              </MetricStrip>

              <Card className="mt-4">
                <CardHeader>
                  <div>
                    <CardTitle>Strategy vs benchmark</CardTitle>
                    <CardDescription>Growth of $1 after transaction costs. Benchmark is costless buy-and-hold of {result.benchmark_ticker}.</CardDescription>
                  </div>
                  <Badge variant="accent">net of costs</Badge>
                </CardHeader>
                <CardContent className="pt-2">
                  <Tabs value={tab} onValueChange={setTab}>
                    <TabsList>
                      <TabsTrigger value="equity">Equity</TabsTrigger>
                      <TabsTrigger value="drawdown">Drawdown</TabsTrigger>
                      <TabsTrigger value="price">Price & signals</TabsTrigger>
                    </TabsList>
                    <TabsContent value="equity">
                      <Plot
                        data={equityTraces}
                        height={320}
                        ariaLabel="Strategy and benchmark equity curves"
                        layout={{
                          yaxis: { title: { text: "Growth of $1", font: { size: 10 } } },
                          xaxis: { type: "date", tickformat: "%Y" },
                          margin: { l: 52, r: 12, t: 8, b: 30 },
                        }}
                      />
                    </TabsContent>
                    <TabsContent value="drawdown">
                      <Plot
                        data={drawdownTraces}
                        height={320}
                        ariaLabel="Underwater drawdown curves"
                        layout={{
                          yaxis: { tickformat: ".0%", title: { text: "Drawdown", font: { size: 10 } } },
                          xaxis: { type: "date", tickformat: "%Y" },
                          margin: { l: 52, r: 12, t: 8, b: 30 },
                        }}
                      />
                    </TabsContent>
                    <TabsContent value="price">
                      <Plot
                        data={priceTraces}
                        height={320}
                        ariaLabel="Price with moving-average overlays"
                        layout={{
                          yaxis: { title: { text: "Price", font: { size: 10 } } },
                          xaxis: { type: "date", tickformat: "%Y" },
                          margin: { l: 52, r: 12, t: 8, b: 30 },
                        }}
                      />
                    </TabsContent>
                  </Tabs>
                </CardContent>
                <DataProvenance notice={result.data_notice} dataset={result.dataset} />
              </Card>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle>Performance detail</CardTitle>
                    <Badge variant="outline">in-sample</Badge>
                  </CardHeader>
                  <CardContent className="p-0">
                    <TableWrap>
                      <Table>
                        <TBody>
                          {[
                            ["Sortino ratio", ratio(metrics.sortino_ratio)],
                            ["Calmar ratio", ratio(metrics.calmar_ratio)],
                            ["Daily volatility", pct(metrics.annualized_volatility / Math.sqrt(252), 3)],
                            ["Daily win rate", pct(metrics.daily_win_rate, 1)],
                            ["Best session", signedPct(metrics.best_day)],
                            ["Worst session", signedPct(metrics.worst_day)],
                            ["Historical VaR 95%", pct(metrics.var_95)],
                            ["Historical CVaR 95%", pct(metrics.cvar_95)],
                            ["Beta vs benchmark", ratio(metrics.beta)],
                            ["Annualized alpha", signedPct(metrics.alpha_annualized)],
                            ["Tracking error", pct(metrics.tracking_error)],
                            ["Information ratio", ratio(metrics.information_ratio)],
                            ["Annualized turnover", ratio(result.turnover.annualized, 2)],
                            ["Annualized cost drag", pct(result.cost_drag_annualized)],
                          ].map(([label, value]) => (
                            <TR key={label}>
                              <TD className="text-faint">{label}</TD>
                              <TDRight className="text-ink">{value}</TDRight>
                            </TR>
                          ))}
                        </TBody>
                      </Table>
                    </TableWrap>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <CardTitle>Calendar-year returns</CardTitle>
                    <Badge variant="outline">net / bench</Badge>
                  </CardHeader>
                  <CardContent className="p-0">
                    <TableWrap className="max-h-[420px] overflow-y-auto">
                      <Table>
                        <THead className="sticky top-0 bg-surface">
                          <tr>
                            <TH>Year</TH>
                            <THRight>Strategy</THRight>
                            <THRight>Benchmark</THRight>
                            <THRight>Excess</THRight>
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
                    <CardTitle>Trade log</CardTitle>
                    <CardDescription>
                      Entry/exit at the execution close. Round-trip returns are shown gross and net of the assumed cost.
                      {result.trades_truncated > 0 ? ` ${result.trades_truncated} earlier trades are omitted.` : ""}
                    </CardDescription>
                  </div>
                  <Badge variant="outline">last {result.trades.length}</Badge>
                </CardHeader>
                <CardContent className="p-0">
                  <TableWrap className="max-h-[380px] overflow-y-auto">
                    <Table>
                      <THead className="sticky top-0 bg-surface">
                        <tr>
                          <TH>Entry</TH>
                          <TH>Exit</TH>
                          <TH>Entry px</TH>
                          <TH>Exit px</TH>
                          <THRight>Days</THRight>
                          <THRight>Gross</THRight>
                          <THRight>Net</THRight>
                        </tr>
                      </THead>
                      <TBody>
                        {result.trades.length ? (
                          [...result.trades].reverse().map((trade) => (
                            <TR key={`${trade.entry_date}-${trade.exit_date ?? "open"}`}>
                              <TD className="text-ink">{trade.entry_date}</TD>
                              <TD>{trade.exit_date ?? <Badge variant="accent">open</Badge>}</TD>
                              <TD>{num(trade.entry_price)}</TD>
                              <TD>{num(trade.exit_price)}</TD>
                              <TDRight>{trade.holding_days}</TDRight>
                              <TDRight className={trade.gross_return >= 0 ? "text-positive" : "text-negative"}>{signedPct(trade.gross_return)}</TDRight>
                              <TDRight className={trade.net_return >= 0 ? "text-positive" : "text-negative"}>{signedPct(trade.net_return)}</TDRight>
                            </TR>
                          ))
                        ) : (
                          <TR>
                            <TD colSpan={7} className="py-6 text-center text-faint">
                              No trades were generated with these parameters.
                            </TD>
                          </TR>
                        )}
                      </TBody>
                    </Table>
                  </TableWrap>
                </CardContent>
                <CardContent className="border-t border-line py-2.5 text-[10px] text-faint">
                  {result.strategy_description}
                </CardContent>
              </Card>

              <Card className="mt-4">
                <CardHeader>
                  <CardTitle>Methodology & limitations</CardTitle>
                </CardHeader>
                <CardContent>
                  <ul className="grid gap-1.5 md:grid-cols-2">
                    {result.assumptions.map((item) => (
                      <li key={item} className="flex gap-2 text-[11px] leading-relaxed text-muted">
                        <span className="mt-[6px] size-1 shrink-0 bg-faint" aria-hidden />
                        {item}
                      </li>
                    ))}
                  </ul>
                  <p className="mt-3 border-t border-line pt-2 text-[10px] text-faint">
                    Saved studies: reproduce this configuration in{" "}
                    <a href="/research" className="text-accent hover:underline">
                      Research Studio
                    </a>{" "}
                    to persist parameters, export the equity CSV, and generate a methodology report.
                  </p>
                </CardContent>
              </Card>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
