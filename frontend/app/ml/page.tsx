"use client";

import { BrainCircuit, Download, Play } from "lucide-react";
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
import { downloadCsv, safeFilename } from "@/lib/download";
import { num, pct, ratio } from "@/lib/format";
import type { AssetList, MLResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

export default function MLPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [task, setTask] = useState("direction");
  const [testFractionPct, setTestFractionPct] = useState(30);
  const [seed, setSeed] = useState(42);
  const [includeEnsemble, setIncludeEnsemble] = useState(true);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const ml = useMutation<Record<string, unknown>, MLResult>("/v1/ml/run");
  const assets = assetsQuery.data?.assets ?? [];

  const run = () => {
    void ml.run({
      ticker,
      task,
      test_fraction: testFractionPct / 100,
      seed,
      include_ensemble: includeEnsemble,
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = ml.data;
  const sortedModels = result ? [...result.models].sort((a, b) => b.cv_mean - a.cv_mean) : [];
  const cvTraces: Data[] = result
    ? [
        {
          type: "bar",
          orientation: "h",
          y: sortedModels.map((model) => model.model),
          x: sortedModels.map((model) => model.cv_mean),
          error_x: { type: "data", array: sortedModels.map((model) => model.cv_std), color: CHART_COLORS.faint, thickness: 0.8, width: 2 },
          marker: {
            color: sortedModels.map((model) => (model.model === result.best_by_cv ? CHART_COLORS.accent : "rgba(123,143,166,0.55)")),
            line: { width: 0 },
          },
          hovertemplate: "%{y}<br>CV %{x:.3f}<extra></extra>",
          name: "CV score",
        },
      ]
    : [];
  const importanceTraces: Data[] = result
    ? [
        {
          type: "bar",
          orientation: "h",
          y: result.permutation_importance.map((row) => row.feature).reverse(),
          x: result.permutation_importance.map((row) => row.mean_importance).reverse(),
          error_x: { type: "data", array: result.permutation_importance.map((row) => row.std_importance).reverse(), color: CHART_COLORS.faint, thickness: 0.8, width: 2 },
          marker: { color: CHART_COLORS.violet },
          hovertemplate: "%{y}<br>importance %{x:.4f}<extra></extra>",
          name: "Permutation importance",
        },
      ]
    : [];

  const errorTraces: Data[] = result
    ? [
        { type: "scatter", mode: "markers", x: result.error_analysis.map((row) => row.actual), y: result.error_analysis.map((row) => row.predicted), marker: { color: CHART_COLORS.accent, size: 3, opacity: 0.55 }, hovertemplate: "actual %{x:.4f}<br>predicted %{y:.4f}<extra></extra>", name: "Test observations" },
        { type: "scatter", mode: "lines", x: [Math.min(...result.error_analysis.map((r) => r.actual)), Math.max(...result.error_analysis.map((r) => r.actual))], y: [Math.min(...result.error_analysis.map((r) => r.actual)), Math.max(...result.error_analysis.map((r) => r.actual))], line: { color: CHART_COLORS.warning, width: 1, dash: "dot" }, name: "Perfect prediction", hoverinfo: "skip" },
      ]
    : [];

  const exportPredictions = () => {
    if (!result) return;
    downloadCsv(`${safeFilename(result.ticker)}-${result.task}-predictions.csv`, ["date", "actual", "predicted", "absolute_error"], result.error_analysis.map((row) => [row.date, row.actual, row.predicted, row.absolute_error]));
  };

  return (
    <div>
      <PageHeader
        eyebrow="Module 09 · Machine learning"
        title="ML Research Lab"
        description="Chronological splits, a purge gap between train and test, time-series cross-validation, leakage-safe preprocessing, constrained CPU models, and baseline comparisons. Models are selected by cross-validation on the training window; test metrics are reported after selection and never used to choose a model."
        actions={<Badge variant="accent">CV-selected only</Badge>}
      />

      <div className="mb-4 grid grid-cols-2 gap-2 rounded-md border border-line bg-surface p-3 sm:grid-cols-4 lg:grid-cols-7">
        <Field label="Asset" htmlFor="ml-asset" className="col-span-2"><AssetSelect id="ml-asset" assets={assets} value={ticker} onChange={setTicker} /></Field>
        <Field label="Task" htmlFor="ml-task" hint="Direction = up/down"><Select id="ml-task" value={task} onChange={(e) => setTask(e.target.value)} options={[{ value: "direction", label: "Direction" }, { value: "return", label: "Return regression" }]} /></Field>
        <Field label="Test share (%)" htmlFor="ml-test"><Input id="ml-test" type="number" min={15} max={40} value={testFractionPct} onChange={(e) => setTestFractionPct(Number(e.target.value))} /></Field>
        <Field label="Seed" htmlFor="ml-seed"><Input id="ml-seed" type="number" min={0} max={4294967295} value={seed} onChange={(e) => setSeed(Number(e.target.value))} /></Field>
        <Field label="Ensemble" htmlFor="ml-ensemble"><Select id="ml-ensemble" value={includeEnsemble ? "yes" : "no"} onChange={(e) => setIncludeEnsemble(e.target.value === "yes")} options={[{ value: "yes", label: "Include" }, { value: "no", label: "Skip" }]} /></Field>
        <div className="flex items-end"><Button className="w-full" onClick={run} disabled={ml.loading}><Play /> {ml.loading ? "Training…" : "Train models"}</Button></div>
      </div>

      {ml.error ? <div className="mb-4"><ErrorBlock message={ml.error} onRetry={run} /></div> : null}
      {ml.loading && !result ? <LoadingBlock label="Building causal features, purging the split, and fitting cross-validated models…" /> : null}

      {result ? (
        <>
          <MetricStrip>
            <Metric label="Best by CV" value={result.best_by_cv} sub={`${result.models.length} candidates`} />
            <Metric label="CV protocol" value={result.protocol.cv.split("(")[0]} sub="expanding time-series" />
            <Metric label="Test rows" value={result.split.test_rows.toLocaleString()} sub={`${result.split.test_start} → ${result.split.test_end}`} />
            <Metric label="Purged rows" value={String(result.split.purged_rows)} sub="between train/test" />
            <Metric label="Features" value={String(result.features.length)} sub="causal construction" />
            <Metric label="Seed" value={String(result.protocol.seed)} sub="reproducible" />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader><div><CardTitle>Cross-validation comparison</CardTitle><CardDescription>Mean CV score with one-standard-deviation error bars. Higher is better for both tasks.</CardDescription></div><Badge variant="outline">train only</Badge></CardHeader>
              <CardContent className="pt-2"><Plot data={cvTraces} height={320} ariaLabel="Cross-validation scores by model" layout={{ xaxis: { title: { text: "CV score", font: { size: 10 } } }, yaxis: { automargin: true }, margin: { l: 110, r: 16, t: 8, b: 36 }, showlegend: false }} /></CardContent>
            </Card>
            <Card>
              <CardHeader><div><CardTitle>Model detail & overfitting gap</CardTitle><CardDescription>Test metrics are held out and not used for selection.</CardDescription></div></CardHeader>
              <CardContent className="p-0">
                <TableWrap className="max-h-[340px] overflow-y-auto">
                  <Table>
                    <THead className="sticky top-0 bg-surface"><tr><TH>Model</TH><THRight>CV mean</THRight><THRight>CV σ</THRight><THRight>Test</THRight><THRight>Gap</THRight></tr></THead>
                    <TBody>
                      {sortedModels.map((model) => (
                        <TR key={model.model} className={model.model === result.best_by_cv ? "bg-accent-soft/40" : ""}>
                          <TD className="text-ink">{model.model === result.best_by_cv ? <Badge variant="accent">{model.model}</Badge> : model.model}</TD>
                          <TDRight>{ratio(model.cv_mean, 3)}</TDRight>
                          <TDRight>{ratio(model.cv_std, 3)}</TDRight>
                          <TDRight>{ratio(model.primary_test_score, 3)}</TDRight>
                          <TDRight className={model.overfit_gap < 0 ? "text-negative" : "text-muted"}>{ratio(model.overfit_gap, 3)}</TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader><div><CardTitle>Permutation importance</CardTitle><CardDescription>Increase in error when a feature is shuffled on the test set. Correlated features split importance.</CardDescription></div></CardHeader>
              <CardContent className="pt-2"><Plot data={importanceTraces} height={300} ariaLabel="Permutation feature importance" layout={{ xaxis: { title: { text: "Mean importance", font: { size: 10 } } }, yaxis: { automargin: true }, margin: { l: 120, r: 16, t: 8, b: 36 }, showlegend: false }} /></CardContent>
            </Card>
            <Card>
              <CardHeader><div><CardTitle>Test-set error analysis</CardTitle><CardDescription>{result.task === "direction" ? "Predicted probability vs realized outcome." : "Predicted vs actual return."} Points on the dotted line are perfect predictions.</CardDescription></div><Button variant="outline" size="sm" onClick={exportPredictions}><Download /> CSV</Button></CardHeader>
              <CardContent className="pt-2"><Plot data={errorTraces} height={300} ariaLabel="Prediction error scatter" layout={{ xaxis: { title: { text: "Actual", font: { size: 10 } } }, yaxis: { title: { text: "Predicted", font: { size: 10 } } }, margin: { l: 52, r: 16, t: 8, b: 38 } }} /></CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><div><CardTitle>Baseline comparison</CardTitle><CardDescription>The naive baseline must be beaten before a model is interesting.</CardDescription></div><Badge variant={sortedModels[0]?.cv_mean > result.baseline.cv_mean ? "warning" : "outline"}>{sortedModels[0]?.cv_mean > result.baseline.cv_mean ? "model beats baseline CV" : "baseline competitive"}</Badge></CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Metric</TH><THRight>Baseline</THRight><THRight>Best by CV</THRight></tr></THead><TBody>
                  {Object.keys(result.baseline.test_metrics).map((metric) => {
                    const best = result.models.find((model) => model.model === result.best_by_cv);
                    return (<TR key={metric}><TD className="text-ink">{metric}</TD><TDRight>{ratio(result.baseline.test_metrics[metric], 4)}</TDRight><TDRight>{ratio(best?.test_metrics[metric] ?? null, 4)}</TDRight></TR>);
                  })}
                  <TR><TD className="text-ink">CV score</TD><TDRight>{ratio(result.baseline.cv_mean, 4)}</TDRight><TDRight>{ratio(sortedModels[0]?.cv_mean ?? null, 4)}</TDRight></TR>
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.split.note}</CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Model card & limitations</CardTitle><BrainCircuit className="size-4 text-accent" aria-hidden /></CardHeader>
              <CardContent className="space-y-3">
                <div className="border border-line bg-panel p-2 text-[10px] leading-relaxed text-muted"><span className="text-ink">Intended use: </span>{result.model_card.intended_use}</div>
                <div className="border border-line bg-panel p-2 text-[10px] leading-relaxed text-muted"><span className="text-ink">Data: </span>{result.model_card.data}</div>
                <NoteList notes={result.model_card.limitations} title="Limitations" />
                <p className="border-t border-line pt-2 text-[9px] leading-relaxed text-faint">{result.model_card.ethical_note}</p>
              </CardContent>
              <DataProvenance notice={result.data_notice} />
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader><CardTitle>Model test metrics</CardTitle><CardDescription>All held-out metrics by candidate. Do not select on these columns.</CardDescription></CardHeader>
            <CardContent className="p-0">
              <TableWrap><Table><THead><tr><TH>Model</TH><THRight>Primary</THRight><THRight>Accuracy</THRight><THRight>F1</THRight><THRight>ROC AUC</THRight><THRight>RMSE</THRight><THRight>R²</THRight><THRight>Overfit gap</THRight></tr></THead><TBody>
                {sortedModels.map((model) => (
                  <TR key={model.model}>
                    <TD className="text-ink">{model.model}</TD>
                    <TDRight>{ratio(model.primary_test_score, 4)}</TDRight>
                    <TDRight>{ratio(model.test_metrics.accuracy, 4)}</TDRight>
                    <TDRight>{ratio(model.test_metrics.f1, 4)}</TDRight>
                    <TDRight>{ratio(model.test_metrics.roc_auc, 4)}</TDRight>
                    <TDRight>{ratio(model.test_metrics.rmse, 4)}</TDRight>
                    <TDRight>{ratio(model.test_metrics.r2, 4)}</TDRight>
                    <TDRight>{ratio(model.overfit_gap, 4)}</TDRight>
                  </TR>
                ))}
              </TBody></Table></TableWrap>
            </CardContent>
            <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">
              Class balance train/test: {pct(result.class_balance.positive_share_train, 1)} / {pct(result.class_balance.positive_share_test, 1)}. Independent test rows: {result.error_analysis.length.toLocaleString()}.
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
