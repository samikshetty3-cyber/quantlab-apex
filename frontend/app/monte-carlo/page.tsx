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
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { pct, num, ratio, signedPct } from "@/lib/format";
import type { AdvancedMonteCarloResult, AssetList, MonteCarloResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

export default function MonteCarloPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [horizon, setHorizon] = useState(252);
  const [simulations, setSimulations] = useState(2000);
  const [seed, setSeed] = useState(42);
  const [muPct, setMuPct] = useState("");
  const [sigmaPct, setSigmaPct] = useState("");
  const [initialValue, setInitialValue] = useState("");
  const [advancedMethod, setAdvancedMethod] = useState("historical");
  const [advancedSims, setAdvancedSims] = useState(2000);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const monteCarlo = useMutation<Record<string, unknown>, MonteCarloResult>("/v1/montecarlo/simulate");
  const advancedSim = useMutation<Record<string, unknown>, AdvancedMonteCarloResult>("/v1/montecarlo/advanced");
  const assets = assetsQuery.data?.assets ?? [];

  const runAdvanced = () => {
    const candidates = [ticker, ...assets.map((asset) => asset.ticker).filter((item) => item !== ticker)].slice(0, 3);
    void advancedSim.run({
      tickers: candidates,
      method: advancedMethod,
      horizon_days: horizon,
      simulations: advancedSims,
      seed,
      initial_value: 100,
      block_size: 20,
      percentiles: [5, 25, 50, 75, 95],
    });
  };

  const run = () => {
    void monteCarlo.run({
      ticker,
      horizon_days: horizon,
      simulations,
      seed,
      mu: muPct.trim() === "" ? null : Number(muPct) / 100,
      sigma: sigmaPct.trim() === "" ? null : Number(sigmaPct) / 100,
      initial_value: initialValue.trim() === "" ? null : Number(initialValue),
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = monteCarlo.data;
  const bandKeys = result ? Object.keys(result.percentile_bands) : [];
  const lowerKey = bandKeys.includes("5") ? "5" : bandKeys[0];
  const upperKey = bandKeys.includes("95") ? "95" : bandKeys[bandKeys.length - 1];
  const innerLower = bandKeys.includes("25") ? "25" : lowerKey;
  const innerUpper = bandKeys.includes("75") ? "75" : upperKey;
  const medianKey = bandKeys.includes("50") ? "50" : bandKeys[Math.floor(bandKeys.length / 2)];

  const fanTraces: Data[] = result
    ? [
        ...result.sample_paths.slice(0, 40).map(
          (path): Data => ({
            type: "scatter",
            mode: "lines",
            x: result.dates,
            y: path,
            line: { color: "rgba(143, 163, 187, 0.14)", width: 0.7 },
            hoverinfo: "skip",
            showlegend: false,
          }),
        ),
        {
          type: "scatter",
          mode: "lines",
          name: `${lowerKey}th percentile`,
          x: result.dates,
          y: result.percentile_bands[lowerKey],
          line: { color: "rgba(61,214,232,0.25)", width: 0.7 },
          hoverinfo: "skip",
          showlegend: false,
        },
        {
          type: "scatter",
          mode: "lines",
          name: `${lowerKey}–${upperKey} band`,
          x: result.dates,
          y: result.percentile_bands[upperKey],
          line: { color: "rgba(61,214,232,0.25)", width: 0.7 },
          fill: "tonexty",
          fillcolor: "rgba(61, 214, 232, 0.10)",
          hovertemplate: "%{x}<br>%{y:.1f}<extra>upper percentile</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: `${innerLower}th percentile`,
          x: result.dates,
          y: result.percentile_bands[innerLower],
          line: { color: "rgba(61,214,232,0.35)", width: 0.7 },
          hoverinfo: "skip",
          showlegend: false,
        },
        {
          type: "scatter",
          mode: "lines",
          name: `${innerLower}–${innerUpper} band`,
          x: result.dates,
          y: result.percentile_bands[innerUpper],
          line: { color: "rgba(61,214,232,0.35)", width: 0.7 },
          fill: "tonexty",
          fillcolor: "rgba(61, 214, 232, 0.16)",
          hovertemplate: "%{x}<br>%{y:.1f}<extra>upper percentile</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Median",
          x: result.dates,
          y: result.percentile_bands[medianKey],
          line: { color: CHART_COLORS.accent, width: 1.6 },
          hovertemplate: "%{x}<br>%{y:.2f}<extra>median</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Initial value",
          x: [result.dates[0], result.dates[result.dates.length - 1]],
          y: [result.initial_value, result.initial_value],
          line: { color: CHART_COLORS.warning, width: 1, dash: "dot" },
          hovertemplate: "%{x}<br>%{y:.2f}<extra>initial</extra>",
        },
      ]
    : [];

  const histogramTraces: Data[] = result
    ? [
        {
          type: "bar",
          x: result.histogram.bin_centers,
          y: result.histogram.counts,
          marker: { color: "rgba(61, 214, 232, 0.5)", line: { color: CHART_COLORS.accent, width: 0.4 } },
          hovertemplate: "terminal value %{x:.1f}<br>%{y} paths<extra></extra>",
          name: "Terminal values",
        },
      ]
    : [];

  const advanced = advancedSim.data;
  const advancedFan: Data[] = advanced
    ? [
        ...advanced.sample_paths.slice(0, 25).map((path): Data => ({ type: "scatter", mode: "lines", x: advanced.dates, y: path, line: { color: "rgba(123,143,166,0.16)", width: 0.6 }, hoverinfo: "skip", showlegend: false })),
        { type: "scatter", mode: "lines", name: "5th percentile", x: advanced.dates, y: advanced.percentile_bands["5"], line: { color: "rgba(17,153,168,0.30)", width: 0.7 }, hoverinfo: "skip", showlegend: false },
        { type: "scatter", mode: "lines", name: "5–95 band", x: advanced.dates, y: advanced.percentile_bands["95"], line: { color: "rgba(17,153,168,0.30)", width: 0.7 }, fill: "tonexty", fillcolor: "rgba(17,153,168,0.10)", hovertemplate: "%{x}<br>%{y:.2f}<extra>p95</extra>" },
        { type: "scatter", mode: "lines", name: "Median", x: advanced.dates, y: advanced.percentile_bands["50"], line: { color: CHART_COLORS.accent, width: 1.7 }, hovertemplate: "%{x}<br>%{y:.2f}<extra>median</extra>" },
      ]
    : [];
  const advancedDrawdown: Data[] = advanced
    ? [{ type: "bar", x: advanced.drawdown_histogram.bin_centers, y: advanced.drawdown_histogram.counts, marker: { color: "rgba(209,83,92,0.55)" }, hovertemplate: "max drawdown %{x:.1%}<br>%{y} paths<extra></extra>" }]
    : [];
  const convergence: Data[] = advanced
    ? [{ type: "scatter", mode: "lines", x: advanced.convergence.running.map((row) => row.simulations), y: advanced.convergence.running.map((row) => row.median), line: { color: CHART_COLORS.accent, width: 1.4 }, hovertemplate: "%{x} paths<br>median %{y:.2f}<extra></extra>" }]
    : [];

  const shapes =
    result && histogramTraces.length
      ? [
          {
            type: "line" as const,
            x0: result.initial_value,
            x1: result.initial_value,
            yref: "paper" as const,
            y0: 0,
            y1: 1,
            line: { color: CHART_COLORS.warning, width: 1, dash: "dot" as const },
          },
          {
            type: "line" as const,
            x0: result.terminal.median,
            x1: result.terminal.median,
            yref: "paper" as const,
            y0: 0,
            y1: 1,
            line: { color: CHART_COLORS.accent, width: 1 },
          },
        ]
      : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 05 · Simulation"
        title="Monte Carlo Lab"
        description="Reproducible geometric Brownian motion paths with explicit drift, volatility, horizon, and seed. Parameters can be estimated from the selected history or overridden. Percentile bands and terminal distributions show the range of simulated outcomes, not a forecast."
        actions={<Badge variant="accent">seed-controlled</Badge>}
      />

      <div className="mb-4 grid grid-cols-1 gap-2 rounded-md border border-line bg-surface px-3 py-2.5 sm:grid-cols-2 lg:grid-cols-8">
        <Field label="Asset" htmlFor="mc-asset" className="lg:col-span-2">
          <AssetSelect id="mc-asset" assets={assets} value={ticker} onChange={setTicker} />
        </Field>
        <Field label="Horizon (days)" htmlFor="mc-horizon">
          <Input id="mc-horizon" type="number" min={1} max={2520} value={horizon} onChange={(e) => setHorizon(Number(e.target.value))} />
        </Field>
        <Field label="Simulations" htmlFor="mc-sims">
          <Input id="mc-sims" type="number" min={10} max={20000} step={100} value={simulations} onChange={(e) => setSimulations(Number(e.target.value))} />
        </Field>
        <Field label="Seed" htmlFor="mc-seed">
          <Input id="mc-seed" type="number" min={0} max={4294967295} value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
        </Field>
        <Field label="μ override (%)" htmlFor="mc-mu" hint="Blank = estimate">
          <Input id="mc-mu" type="number" step="0.5" placeholder="estimated" value={muPct} onChange={(e) => setMuPct(e.target.value)} />
        </Field>
        <Field label="σ override (%)" htmlFor="mc-sigma" hint="Blank = estimate">
          <Input id="mc-sigma" type="number" step="0.5" placeholder="estimated" value={sigmaPct} onChange={(e) => setSigmaPct(e.target.value)} />
        </Field>
        <Field label="Initial value" htmlFor="mc-s0" hint="Blank = last close">
          <Input id="mc-s0" type="number" step="1" placeholder="last close" value={initialValue} onChange={(e) => setInitialValue(e.target.value)} />
        </Field>
        <div className="flex items-end">
          <Button className="w-full" onClick={run} disabled={monteCarlo.loading}>
            <Play /> {monteCarlo.loading ? "Simulating…" : "Simulate"}
          </Button>
        </div>
      </div>

      {monteCarlo.error ? <div className="mb-4"><ErrorBlock message={monteCarlo.error} onRetry={run} /></div> : null}
      {monteCarlo.loading && !result ? <LoadingBlock label="Generating seeded GBM paths…" /> : null}

      {result ? (
        <>
          <MetricStrip>
            <Metric label="Median terminal" value={num(result.terminal.median)} sub={`from ${num(result.initial_value)}`} />
            <Metric label="Mean terminal" value={num(result.terminal.mean)} sub="lognormal mean" />
            <Metric label="Probability of loss" value={pct(result.probabilities.prob_loss, 1)} tone="negative" sub={`${result.simulations.toLocaleString()} paths`} />
            <Metric label="5th percentile" value={num(result.terminal.percentiles["5"])} sub="terminal value" />
            <Metric label="95th percentile" value={num(result.terminal.percentiles["95"])} sub="terminal value" />
            <Metric label="Terminal VaR 95%" value={pct(result.risk.var_95_terminal_loss / result.initial_value, 1)} tone="negative" sub="loss vs initial" />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Simulated paths and percentile envelope</CardTitle>
                  <CardDescription>
                    {result.simulations.toLocaleString()} paths · seed {result.seed} · μ {pct(result.parameters.mu)} · σ{" "}
                    {pct(result.parameters.sigma)}
                  </CardDescription>
                </div>
                <Badge variant="accent">seed {result.seed}</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={fanTraces}
                  height={340}
                  ariaLabel={`Monte Carlo percentile bands for ${result.ticker}`}
                  layout={{
                    yaxis: { title: { text: "Simulated value", font: { size: 10 } } },
                    xaxis: { type: "date" },
                    margin: { l: 52, r: 12, t: 8, b: 30 },
                  }}
                />
              </CardContent>
              <DataProvenance notice={result.data_notice} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Terminal distribution</CardTitle>
                  <CardDescription>Value at the end of the horizon across all paths.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={histogramTraces}
                  height={320}
                  ariaLabel="Histogram of terminal simulated values"
                  layout={{
                    bargap: 0.04,
                    shapes,
                    xaxis: { title: { text: "Terminal value", font: { size: 10 } } },
                    yaxis: { title: { text: "Paths", font: { size: 10 } } },
                    showlegend: false,
                    margin: { l: 42, r: 12, t: 8, b: 34 },
                  }}
                />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[10px] text-faint">
                Dotted line = initial value · solid line = median. Skew is expected under GBM.
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Simulation parameters</CardTitle>
                <Badge variant="outline">annualized</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <table className="w-full text-[11px]">
                  <tbody>
                    {[
                      ["Asset", result.ticker],
                      ["As of", result.as_of],
                      ["Horizon", `${result.horizon_days} trading days`],
                      ["Simulations", result.simulations.toLocaleString()],
                      ["Seed", String(result.seed)],
                      ["Drift μ", `${pct(result.parameters.mu)} (${result.parameters.mu_source})`],
                      ["Volatility σ", `${pct(result.parameters.sigma)} (${result.parameters.sigma_source})`],
                      ["Estimated μ", pct(result.parameters.estimated_mu)],
                      ["Estimated σ", pct(result.parameters.estimated_sigma)],
                      ["Initial value", num(result.initial_value)],
                      ["Terminal CVaR 95%", pct(result.risk.cvar_95_terminal_loss / result.initial_value, 1)],
                      ["P(gain > 10%)", pct(result.probabilities.prob_gain_10pct, 1)],
                      ["P(loss > 10%)", pct(result.probabilities.prob_loss_10pct, 1)],
                    ].map(([label, value]) => (
                      <tr key={label} className="border-b border-line/60 last:border-0">
                        <td className="px-4 py-2 text-faint">{label}</td>
                        <td className="tnum px-4 py-2 text-right text-ink">{value}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Assumptions & limitations</CardTitle>
                <Badge variant="warning">not a forecast</Badge>
              </CardHeader>
              <CardContent>
                <NoteList notes={result.assumptions} title="GBM assumptions" />
                <div className="mt-3 border-t border-line pt-2">
                  <NoteList notes={[result.data_notice.disclaimer]} title="Data & use" />
                </div>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Percentile outcomes</CardTitle>
              <CardDescription>Terminal value distribution summary. Percentiles are descriptive order statistics of the simulation.</CardDescription>
            </CardHeader>
            <CardContent>
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {Object.entries(result.terminal.percentiles).map(([percentile, value]) => (
                  <div key={percentile} className="border border-line bg-input px-3 py-2">
                    <div className="label-caps">p{percentile}</div>
                    <div className="tnum mt-1 text-sm text-ink">{num(value)}</div>
                    <div className="text-[10px] text-faint">{signedPct(value / result.initial_value - 1)}</div>
                  </div>
                ))}
              </div>
              <div className="mt-3 flex flex-wrap gap-x-6 gap-y-1 text-[10px] text-faint">
                <span>Simulated annualized terminal dispersion: {pct(result.parameters.sigma)}</span>
                <span>Minimum: {num(result.terminal.min)}</span>
                <span>Maximum: {num(result.terminal.max)}</span>
                <span>Std dev: {num(result.terminal.std)}</span>
                <span>Simulation paths are reproducible only with identical parameters and seed.</span>
              </div>
            </CardContent>
          </Card>
          <Card className="mt-4">
            <CardHeader>
              <div><CardTitle>Advanced stochastic laboratory</CardTitle><CardDescription>Historical and circular block bootstrap, or correlated GBM across up to three assets. Empirical methods preserve observed fat tails but assume the sample is representative; GBM imposes lognormality and constant parameters.</CardDescription></div>
              <Badge variant="accent">seed-controlled</Badge>
            </CardHeader>
            <CardContent>
              <div className="flex flex-wrap items-end gap-2 border-b border-line pb-3">
                <Field label="Method" htmlFor="mc-method" className="w-[190px]"><Select id="mc-method" value={advancedMethod} onChange={(e) => setAdvancedMethod(e.target.value)} options={[{ value: "historical", label: "Historical bootstrap" }, { value: "block_bootstrap", label: "Block bootstrap" }, { value: "gbm", label: "GBM (single asset)" }, { value: "correlated_gbm", label: "Correlated GBM" }]} /></Field>
                <Field label="Paths" htmlFor="mc-adv-sims" className="w-[120px]"><Input id="mc-adv-sims" type="number" min={100} max={20000} step={100} value={advancedSims} onChange={(e) => setAdvancedSims(Number(e.target.value))} /></Field>
                <p className="flex-1 text-[10px] leading-relaxed text-faint">Uses the selected asset plus up to two others from the research universe, the current horizon and seed, and $100 initial value.</p>
                <Button onClick={runAdvanced} disabled={advancedSim.loading}><Play /> {advancedSim.loading ? "Simulating…" : "Run advanced"}</Button>
              </div>
              {advancedSim.error ? <div className="mt-3"><ErrorBlock message={advancedSim.error} onRetry={runAdvanced} /></div> : null}
              {advancedSim.loading && !advanced ? <div className="mt-3"><LoadingBlock label="Resampling blocks and preserving cross-asset dependence…" /></div> : null}
              {!advanced && !advancedSim.loading ? <p className="py-5 text-center text-[10px] text-faint">Run the advanced laboratory to compare bootstrap uncertainty, drawdown distributions, and convergence.</p> : null}
              {advanced ? (
                <>
                  <div className="mt-3 grid grid-cols-2 gap-2 text-[10px] sm:grid-cols-4 lg:grid-cols-7">
                    {[
                      ["Method", advanced.method_label],
                      ["Median terminal", num(advanced.terminal.median)],
                      ["P(loss)", pct(advanced.probabilities.prob_loss, 1)],
                      ["VaR 95%", pct(advanced.risk.var_95_terminal_loss / advanced.initial_value, 1)],
                      ["CVaR 95%", pct(advanced.risk.cvar_95_terminal_loss / advanced.initial_value, 1)],
                      ["Median max DD", pct(advanced.drawdown_distribution.median, 1)],
                      ["Converged", advanced.convergence.converged_heuristic ? "heuristic yes" : "no"],
                    ].map(([label, value]) => (<div key={label} className="border border-line bg-panel p-2"><div className="text-faint">{label}</div><div className="tnum mt-0.5 truncate text-ink">{value}</div></div>))}
                  </div>
                  <div className="mt-3 grid grid-cols-1 gap-4 xl:grid-cols-3">
                    <Card><CardHeader><CardTitle>Fan chart</CardTitle><Badge variant="outline">{advanced.simulations.toLocaleString()} paths</Badge></CardHeader><CardContent className="pt-2"><Plot data={advancedFan} height={250} ariaLabel="Advanced simulation percentile fan" layout={{ yaxis: { title: { text: "Value", font: { size: 10 } } }, xaxis: { type: "date" }, margin: { l: 46, r: 10, t: 8, b: 28 } }} /></CardContent></Card>
                    <Card><CardHeader><CardTitle>Max drawdown distribution</CardTitle></CardHeader><CardContent className="pt-2"><Plot data={advancedDrawdown} height={250} ariaLabel="Simulated maximum drawdown histogram" layout={{ bargap: 0.03, xaxis: { tickformat: ".0%", title: { text: "Max drawdown", font: { size: 10 } } }, yaxis: { title: { text: "Paths", font: { size: 10 } } }, margin: { l: 46, r: 10, t: 8, b: 30 } }} /></CardContent><CardContent className="border-t border-line py-2 text-[9px] text-faint">{advanced.drawdown_distribution.note}</CardContent></Card>
                    <Card><CardHeader><CardTitle>Convergence</CardTitle></CardHeader><CardContent className="pt-2"><Plot data={convergence} height={250} ariaLabel="Running median convergence" layout={{ xaxis: { title: { text: "Simulations", font: { size: 10 } } }, yaxis: { title: { text: "Running median", font: { size: 10 } } }, margin: { l: 46, r: 10, t: 8, b: 30 }, showlegend: false }} /></CardContent><CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{advanced.convergence.note} Relative SE of mean: {pct(advanced.convergence.relative_standard_error_of_mean, 2)}.</CardContent></Card>
                  </div>
                  <div className="mt-3 border-t border-line pt-2 text-[9px] leading-relaxed text-faint">{advanced.assumptions.join(" ")}</div>
                </>
              ) : null}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
