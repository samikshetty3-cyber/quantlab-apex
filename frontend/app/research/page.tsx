"use client";

import { Download, FileJson, FileText, FlaskConical, Package, Play, Plus } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CheckboxRow, Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { apiFetch, apiPathUrl, errorMessage } from "@/lib/api";
import { pct, ratio, signedPct } from "@/lib/format";
import type { AssetList, ResearchProject, ResearchRun } from "@/lib/types";
import { useApi } from "@/lib/use-api";

const METHODS = [
  { value: "backtest", label: "Strategy backtest" },
  { value: "volatility", label: "Volatility analysis" },
  { value: "risk", label: "Risk analysis" },
  { value: "portfolio", label: "Portfolio optimization" },
];

const STRATEGIES = [
  { value: "ma_crossover", label: "MA crossover" },
  { value: "momentum", label: "Time-series momentum" },
  { value: "mean_reversion", label: "Mean reversion" },
  { value: "buy_hold", label: "Buy & hold" },
];

interface ComparePayload {
  runs: { id: string; name: string; method: string; project: string | null; created_at: string; metrics: Record<string, number | null>; headline: Record<string, number | string | null> | null }[];
  warning: string;
}

export default function ResearchPage() {
  const [projectId, setProjectId] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [projectName, setProjectName] = useState("");
  const [hypothesis, setHypothesis] = useState("");
  const [description, setDescription] = useState("");
  const [assumptions, setAssumptions] = useState("Data is synthetic and covers 2005–2024.\nSignals use only information available at the close.");
  const [limitations, setLimitations] = useState("In-sample results do not establish an investable edge.\nNo taxes, borrow costs, or market impact are modeled.");
  const [createError, setCreateError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);

  const [method, setMethod] = useState("backtest");
  const [runName, setRunName] = useState("Baseline specification");
  const [runNotes, setRunNotes] = useState("");
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [start, setStart] = useState("2015-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [strategy, setStrategy] = useState("ma_crossover");
  const [fastWindow, setFastWindow] = useState(20);
  const [slowWindow, setSlowWindow] = useState(100);
  const [costBps, setCostBps] = useState(10);
  const [portfolioTickers, setPortfolioTickers] = useState<string[]>(["QLX-ALPHA", "QLX-BRAVO", "QLX-CHARLIE", "QLX-DELTA"]);
  const [runBusy, setRunBusy] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);

  const projectsQuery = useApi<{ projects: ResearchProject[] }>("/v1/research/projects");
  const projectQuery = useApi<ResearchProject>(projectId ? `/v1/research/projects/${projectId}` : null);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const runQuery = useApi<ResearchRun>(selectedRunId ? `/v1/research/runs/${selectedRunId}` : null);
  const assets = assetsQuery.data?.assets ?? [];
  const projects = projectsQuery.data?.projects ?? [];
  const project = projectQuery.data;

  useEffect(() => {
    if (!projectId && projects.length) setProjectId(projects[0].id);
  }, [projects, projectId]);

  useEffect(() => {
    setSelectedRunId(null);
  }, [projectId]);

  useEffect(() => {
    if (!selectedRunId && project?.runs.length) setSelectedRunId(project.runs[project.runs.length - 1].id);
  }, [project, selectedRunId]);

  const compareIds = useMemo(() => project?.runs.slice(-5).map((run) => run.id).join(",") ?? "", [project]);
  const compareQuery = useApi<ComparePayload>(compareIds.includes(",") ? `/v1/research/compare?run_ids=${encodeURIComponent(compareIds)}` : null);
  const selectedRun = runQuery.data;

  const createProject = async () => {
    setCreating(true);
    setCreateError(null);
    try {
      const created = await apiFetch<ResearchProject>("/v1/research/projects", {
        method: "POST",
        body: JSON.stringify({
          name: projectName.trim(),
          hypothesis: hypothesis.trim(),
          description: description.trim(),
          assumptions: assumptions.split("\n").map((value) => value.trim()).filter(Boolean),
          limitations: limitations.split("\n").map((value) => value.trim()).filter(Boolean),
        }),
      });
      setProjectId(created.id);
      setProjectName("");
      setHypothesis("");
      setDescription("");
      setShowCreate(false);
      projectsQuery.reload();
    } catch (error) {
      setCreateError(errorMessage(error));
    } finally {
      setCreating(false);
    }
  };

  const runExperiment = async () => {
    if (!projectId) return;
    setRunBusy(true);
    setRunError(null);
    const base = { name: runName.trim() || `${method} run`, notes: runNotes, start, end };
    const body =
      method === "portfolio"
        ? { ...base, tickers: portfolioTickers, risk_free: 0.02, frontier_points: 30, covariance: "ledoit_wolf", max_weight: 0.5 }
        : method === "risk"
          ? { ...base, ticker, benchmark: "QLX-BENCH", risk_free: 0.02, confidences: [0.95, 0.99], corr_tickers: assets.filter((item) => item.sector !== "Index").slice(0, 4).map((item) => item.ticker) }
          : method === "volatility"
            ? { ...base, ticker, windows: [21, 63], ewma_decay: 0.94 }
            : { ...base, ticker, strategy, fast_window: fastWindow, slow_window: slowWindow, cost_bps: costBps, risk_free: 0.02 };
    try {
      const result = await apiFetch<ResearchRun>(`/v1/research/projects/${projectId}/runs/${method}`, { method: "POST", body: JSON.stringify(body) });
      setSelectedRunId(result.id);
      projectQuery.reload();
      projectsQuery.reload();
      setRunNotes("");
    } catch (error) {
      setRunError(errorMessage(error));
    } finally {
      setRunBusy(false);
    }
  };

  return (
    <div>
      <PageHeader
        eyebrow="Module 11 · Reproducible research"
        title="Research Studio"
        description="Create projects with explicit hypotheses, assumptions, and limitations. Runs execute only structured, server-supported methods—never arbitrary user code—and persist configurations, dataset fingerprints, metrics, result CSVs, Markdown reports, and SHA-256 manifests."
        actions={<><Badge variant="accent">structured methods only</Badge>{project ? <Button variant="secondary" size="sm" asChild><a href={apiPathUrl(`/api/v1/research/projects/${project.id}/bundle.zip`)} download><Package /> Project bundle</a></Button> : null}</>}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_1fr]">
        <div className="space-y-3">
          <Card>
            <CardHeader><div><CardTitle>Projects</CardTitle><CardDescription>{projects.length} saved locally</CardDescription></div><FlaskConical className="size-4 text-accent" aria-hidden /></CardHeader>
            <CardContent className="p-0">
              {projects.map((item) => (
                <button key={item.id} type="button" onClick={() => setProjectId(item.id)} className={`flex w-full items-start gap-2 border-b border-line px-3 py-2 text-left last:border-0 ${item.id === projectId ? "bg-accent-soft" : "hover:bg-panel"}`} aria-pressed={item.id === projectId}>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[11px] text-ink">{item.name}</span>
                    <span className="mt-0.5 block truncate text-[9px] text-faint">{item.hypothesis}</span>
                  </span>
                  <Badge variant="outline">{item.run_count}</Badge>
                </button>
              ))}
              {!projects.length && !projectsQuery.loading ? <p className="px-3 py-6 text-[10px] leading-relaxed text-faint">No projects yet. Create one with a falsifiable hypothesis before running analyses.</p> : null}
              {projectsQuery.error ? <div className="p-3"><ErrorBlock message={projectsQuery.error} onRetry={projectsQuery.reload} /></div> : null}
            </CardContent>
            <CardContent className="border-t border-line py-2">
              <Button variant="outline" size="sm" className="w-full" onClick={() => setShowCreate((value) => !value)}><Plus /> New project</Button>
            </CardContent>
          </Card>

          {showCreate ? (
            <Card>
              <CardHeader><CardTitle>New research project</CardTitle></CardHeader>
              <CardContent className="space-y-2">
                <Field label="Name" htmlFor="rp-name"><Input id="rp-name" value={projectName} onChange={(e) => setProjectName(e.target.value)} placeholder="Volatility regime persistence" /></Field>
                <Field label="Hypothesis (required)" htmlFor="rp-hyp"><textarea id="rp-hyp" value={hypothesis} onChange={(e) => setHypothesis(e.target.value)} rows={3} className="focus-ring w-full resize-y border border-line bg-panel px-2 py-1.5 text-[11px] text-ink" placeholder="State a testable claim, not a desired conclusion." /></Field>
                <Field label="Description" htmlFor="rp-desc"><textarea id="rp-desc" value={description} onChange={(e) => setDescription(e.target.value)} rows={2} className="focus-ring w-full resize-y border border-line bg-panel px-2 py-1.5 text-[11px] text-ink" /></Field>
                <Field label="Assumptions (one per line)" htmlFor="rp-assume"><textarea id="rp-assume" value={assumptions} onChange={(e) => setAssumptions(e.target.value)} rows={2} className="focus-ring w-full resize-y border border-line bg-panel px-2 py-1.5 text-[11px] text-ink" /></Field>
                <Field label="Limitations (one per line)" htmlFor="rp-limit"><textarea id="rp-limit" value={limitations} onChange={(e) => setLimitations(e.target.value)} rows={2} className="focus-ring w-full resize-y border border-line bg-panel px-2 py-1.5 text-[11px] text-ink" /></Field>
                {createError ? <p className="text-[10px] text-negative">{createError}</p> : null}
                <Button className="w-full" onClick={() => void createProject()} disabled={creating || projectName.trim().length < 3 || hypothesis.trim().length < 10}><Plus /> {creating ? "Creating…" : "Create project"}</Button>
                <p className="text-[9px] leading-relaxed text-faint">Hypothesis must be 10–4,000 characters. Assumptions and limitations are stored in every exported manifest.</p>
              </CardContent>
            </Card>
          ) : null}

          {project ? (
            <Card>
              <CardHeader><CardTitle>Project record</CardTitle><Badge variant="outline">{project.id}</Badge></CardHeader>
              <CardContent className="space-y-2 text-[10px] leading-relaxed">
                <p className="text-[11px] text-ink">{project.hypothesis}</p>
                {project.description ? <p className="text-muted">{project.description}</p> : null}
                <div><div className="label-caps mb-1">Assumptions</div><ul className="space-y-1 text-muted">{project.assumptions.map((item) => <li key={item}>— {item}</li>)}</ul></div>
                <div><div className="label-caps mb-1">Limitations</div><ul className="space-y-1 text-muted">{project.limitations.map((item) => <li key={item}>— {item}</li>)}</ul></div>
                <div className="border-t border-line pt-2 text-[9px] text-faint">Created {project.created_at.slice(0, 19).replace("T", " ")} UTC · {project.run_count} runs<br />Legacy free-form experiments remain available at <a href="/research/experiments" className="text-accent hover:underline">/research/experiments</a>.</div>
              </CardContent>
            </Card>
          ) : null}
        </div>

        <div className="min-w-0 space-y-4">
          {projectQuery.loading && !project ? <LoadingBlock label="Loading project and its run history…" /> : null}
          {projectQuery.error ? <ErrorBlock message={projectQuery.error} onRetry={projectQuery.reload} /> : null}

          {project ? (
            <>
              <Card>
                <CardHeader><div><CardTitle>Execute structured method</CardTitle><CardDescription>Only supported parameters are accepted. No Python, shell, or arbitrary expressions are evaluated.</CardDescription></div><Badge variant="accent">server-side</Badge></CardHeader>
                <CardContent className="space-y-3">
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                    <Field label="Method" htmlFor="rr-method"><Select id="rr-method" value={method} onChange={(e) => setMethod(e.target.value)} options={METHODS} /></Field>
                    <Field label="Run name" htmlFor="rr-name"><Input id="rr-name" value={runName} onChange={(e) => setRunName(e.target.value)} /></Field>
                    <Field label="Start" htmlFor="rr-start"><Input id="rr-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} /></Field>
                    <Field label="End" htmlFor="rr-end"><Input id="rr-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} /></Field>
                  </div>
                  {method !== "portfolio" ? (
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                      <Field label="Asset" htmlFor="rr-asset" className="lg:col-span-2"><AssetSelect id="rr-asset" assets={assets} value={ticker} onChange={setTicker} /></Field>
                      {method === "backtest" ? (
                        <>
                          <Field label="Strategy" htmlFor="rr-strategy"><Select id="rr-strategy" value={strategy} onChange={(e) => setStrategy(e.target.value)} options={STRATEGIES} /></Field>
                          <div className="grid grid-cols-2 gap-2">
                            <Field label="Fast" htmlFor="rr-fast"><Input id="rr-fast" type="number" min={2} max={500} value={fastWindow} onChange={(e) => setFastWindow(Number(e.target.value))} /></Field>
                            <Field label="Slow" htmlFor="rr-slow"><Input id="rr-slow" type="number" min={3} max={500} value={slowWindow} onChange={(e) => setSlowWindow(Number(e.target.value))} /></Field>
                          </div>
                        </>
                      ) : null}
                      {method === "volatility" ? <div className="flex items-end pb-2 text-[10px] text-faint lg:col-span-2">Windows 21 / 63 sessions · EWMA λ = 0.94</div> : null}
                      {method === "risk" ? <div className="flex items-end pb-2 text-[10px] text-faint lg:col-span-2">Benchmark QLX-BENCH · confidence 95% / 99%</div> : null}
                    </div>
                  ) : (
                    <div>
                      <div className="label-caps mb-1">Portfolio universe</div>
                      <div className="flex flex-wrap gap-x-4 gap-y-1">
                        {assets.filter((asset) => asset.sector !== "Index").map((asset) => (
                          <CheckboxRow key={asset.ticker} label={asset.ticker} checked={portfolioTickers.includes(asset.ticker)} onChange={(checked) => setPortfolioTickers((current) => checked ? [...current, asset.ticker] : current.filter((item) => item !== asset.ticker))} />
                        ))}
                      </div>
                      <p className="mt-1 text-[9px] text-faint">Ledoit-Wolf covariance · 30 frontier points · 50% max weight · long only.</p>
                    </div>
                  )}
                  {method === "backtest" ? <Field label="Cost (bps)" htmlFor="rr-cost" className="max-w-[140px]"><Input id="rr-cost" type="number" min={0} max={500} value={costBps} onChange={(e) => setCostBps(Number(e.target.value))} /></Field> : null}
                  <Field label="Run notes" htmlFor="rr-notes"><textarea id="rr-notes" value={runNotes} onChange={(e) => setRunNotes(e.target.value)} rows={2} className="focus-ring w-full resize-y border border-line bg-panel px-2 py-1.5 text-[11px] text-ink" placeholder="Deviations from the project hypothesis, sample caveats, next checks…" /></Field>
                  {runError ? <ErrorBlock message={runError} /> : null}
                  <Button onClick={() => void runExperiment()} disabled={runBusy || (method === "portfolio" && portfolioTickers.length < 2)}><Play /> {runBusy ? "Running & persisting…" : "Run and save"}</Button>
                </CardContent>
              </Card>

              <Card>
                <CardHeader><div><CardTitle>Runs</CardTitle><CardDescription>Every run stores its configuration, dataset versions, metrics, full payload, report, and manifest.</CardDescription></div><Badge variant="outline">{project.runs.length} saved</Badge></CardHeader>
                <CardContent className="p-0">
                  {project.runs.length ? (
                    <TableWrap><Table><THead><tr><TH>Run</TH><TH>Method</TH><THRight>Sharpe</THRight><THRight>Return</THRight><TH>Created</TH></tr></THead><TBody>
                      {[...project.runs].reverse().map((run) => (
                        <TR key={run.id} className={`cursor-pointer ${run.id === selectedRunId ? "bg-accent-soft/50" : "hover:bg-panel"}`} onClick={() => setSelectedRunId(run.id)}>
                          <TD className="max-w-[220px] truncate text-ink">{run.name}</TD>
                          <TD className="capitalize">{run.method}</TD>
                          <TDRight>{ratio(run.metrics.sharpe_ratio as number | null)}</TDRight>
                          <TDRight className={((run.metrics.total_return as number) ?? 0) >= 0 ? "text-positive" : "text-negative"}>{signedPct(run.metrics.total_return as number | null)}</TDRight>
                          <TD className="text-[9px] text-faint">{run.created_at.slice(0, 19).replace("T", " ")}</TD>
                        </TR>
                      ))}
                    </TBody></Table></TableWrap>
                  ) : <p className="px-4 py-8 text-center text-[10px] text-faint">No runs yet. Configure a method above and run it.</p>}
                </CardContent>
              </Card>

              {runQuery.error ? <ErrorBlock message={runQuery.error} onRetry={runQuery.reload} /> : null}
              {selectedRunId && !selectedRun && runQuery.loading ? <LoadingBlock label="Loading run configuration and provenance…" /> : null}
              {selectedRun ? (
                <>
                  <MetricStrip>
                    {Object.entries(selectedRun.metrics).filter(([, value]) => typeof value === "number").slice(0, 6).map(([key, value]) => (
                      <Metric key={key} label={key.replaceAll("_", " ")} value={key.includes("return") || key.includes("drawdown") || key.includes("volatility") ? pct(value as number) : ratio(value as number, 3)} sub="from persisted run" />
                    ))}
                  </MetricStrip>
                  <Card>
                    <CardHeader>
                      <div><CardTitle>{selectedRun.name}</CardTitle><CardDescription>{selectedRun.method} · {selectedRun.created_at.slice(0, 19).replace("T", " ")} UTC · run {selectedRun.id}</CardDescription></div>
                      <div className="flex flex-wrap gap-2">
                        <Button variant="secondary" size="sm" asChild><a href={apiPathUrl(selectedRun.results_csv_url)} download><Download /> CSV</a></Button>
                        <Button variant="secondary" size="sm" asChild><a href={apiPathUrl(selectedRun.report_url)} download><FileText /> Report</a></Button>
                        <Button variant="secondary" size="sm" asChild><a href={apiPathUrl(selectedRun.manifest_url)} download><FileJson /> Manifest</a></Button>
                      </div>
                    </CardHeader>
                    <CardContent className="grid gap-4 border-t border-line pt-3 md:grid-cols-2">
                      <div className="min-w-0">
                        <div className="label-caps mb-1.5">Recorded configuration</div>
                        <div className="max-h-[260px] overflow-y-auto border border-line">
                          {Object.entries(selectedRun.config).map(([key, value]) => (
                            <div key={key} className="flex justify-between gap-3 border-b border-line px-2 py-1 text-[10px] last:border-0"><span className="text-faint">{key}</span><span className="tnum max-w-[60%] truncate text-right text-ink" title={JSON.stringify(value)}>{Array.isArray(value) ? value.join(", ") : String(value)}</span></div>
                          ))}
                        </div>
                      </div>
                      <div className="min-w-0 space-y-2">
                        <div className="label-caps">Method notes & limitations</div>
                        <NoteList notes={[...(selectedRun.summary.method_notes ?? []), ...(selectedRun.summary.limitations ?? [])]} />
                        <div className="border-t border-line pt-2 text-[9px] leading-relaxed text-faint">Datasets: {selectedRun.datasets.map((dataset) => `${dataset.ticker} (${dataset.fingerprint?.slice(0, 12)}…)`).join(" · ")}</div>
                      </div>
                    </CardContent>
                    <DataProvenance notice={selectedRun.data_notice} />
                  </Card>
                </>
              ) : null}

              {compareQuery.data ? (
                <Card>
                  <CardHeader><div><CardTitle>Within-project comparison</CardTitle><CardDescription>{compareQuery.data.warning}</CardDescription></div><Badge variant="warning">method heterogeneity</Badge></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap><Table><THead><tr><TH>Run</TH><TH>Method</TH><THRight>Headline</THRight><TH>Created</TH></tr></THead><TBody>
                      {compareQuery.data.runs.map((run) => (
                        <TR key={run.id}><TD className="text-ink">{run.name}</TD><TD className="capitalize">{run.method}</TD><TD className="max-w-[280px] truncate text-[9px]" title={JSON.stringify(run.headline)}>{run.headline ? Object.entries(run.headline).map(([key, value]) => `${key}: ${typeof value === "number" ? value.toFixed(3) : value}`).join(" · ") : "—"}</TD><TD className="text-[9px] text-faint">{run.created_at.slice(0, 10)}</TD></TR>
                      ))}
                    </TBody></Table></TableWrap>
                  </CardContent>
                </Card>
              ) : null}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
