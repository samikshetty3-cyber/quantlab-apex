"use client";

import { AlertOctagon, CheckCircle2, Download, Play, ShieldQuestion, XCircle } from "lucide-react";
import { useEffect, useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CheckboxRow, Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TR, Table, TableWrap } from "@/components/ui/table";
import { downloadJson } from "@/lib/download";
import { num, pct, ratio } from "@/lib/format";
import type { AssetList, AuditSeverity, ResearchAuditResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const SEVERITY_STYLE: Record<AuditSeverity, { badge: "negative" | "warning" | "accent" | "default" | "outline"; label: string }> = {
  critical: { badge: "negative", label: "Critical" },
  high: { badge: "warning", label: "High" },
  medium: { badge: "accent", label: "Medium" },
  low: { badge: "default", label: "Low" },
  info: { badge: "outline", label: "Info" },
};

const PROTOCOL_PRESETS = [
  {
    id: "leaky",
    label: "Leaky backtest",
    description: "Same-bar signal, zero costs, 120 trials — every classic error at once.",
    values: { cost_bps: 0, signal_lag: 0, parameter_trials: 120 },
  },
  {
    id: "honest",
    label: "Documented protocol",
    description: "One-bar lag, realistic costs, a single declared configuration.",
    values: { cost_bps: 10, signal_lag: 1, parameter_trials: 1 },
  },
  {
    id: "search",
    label: "Large search",
    description: "500 trials with costs but no declared holdout.",
    values: { cost_bps: 10, signal_lag: 1, parameter_trials: 500 },
  },
];

export default function DiagnosticsPage() {
  const assets = useApi<AssetList>("/v1/market/assets");
  const audit = useMutation<Record<string, unknown>, ResearchAuditResult>("/v1/diagnostics/audit");

  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [costBps, setCostBps] = useState(10);
  const [signalLag, setSignalLag] = useState(1);
  const [trials, setTrials] = useState(1);
  const [trainStart, setTrainStart] = useState("");
  const [trainEnd, setTrainEnd] = useState("");
  const [testStart, setTestStart] = useState("");
  const [testEnd, setTestEnd] = useState("");
  const [statedOos, setStatedOos] = useState(false);

  const run = () =>
    void audit.run({
      ticker,
      cost_bps: costBps,
      signal_lag: signalLag,
      parameter_trials: trials,
      train_start: trainStart || null,
      train_end: trainEnd || null,
      test_start: testStart || null,
      test_end: testEnd || null,
      stated_out_of_sample: statedOos,
    });

  useEffect(() => {
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = audit.data;
  const counts = result?.scorecard.severity_counts;

  const verdictTone = result
    ? result.scorecard.verdict === "Blocking issues found"
      ? "border-negative/40 bg-negative/10"
      : result.scorecard.verdict === "Review required"
        ? "border-warning/40 bg-warning/10"
        : "border-line bg-surface"
    : "border-line bg-surface";

  return (
    <div>
      <PageHeader
        eyebrow="Module · Research intelligence"
        title="Research Diagnostics"
        description="Deterministic, rule-based checks on a dataset and a declared research protocol: sample size, missingness, tails, dependence, stationarity, timing, costs, multiple testing, and holdout separation. No AI service is involved, and passing the checks is not evidence that a result is valid."
        actions={
          <>
            <Badge variant="outline">deterministic rules</Badge>
            <Badge variant="warning">not a validation score</Badge>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_1fr]">
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>Declared protocol</CardTitle>
            <ShieldQuestion className="size-4 text-accent" aria-hidden />
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Preset" htmlFor="diag-preset" hint="Loads a declared protocol; edit any field afterwards.">
              <Select
                id="diag-preset"
                value=""
                onChange={(event) => {
                  const preset = PROTOCOL_PRESETS.find((row) => row.id === event.target.value);
                  if (!preset) return;
                  setCostBps(preset.values.cost_bps);
                  setSignalLag(preset.values.signal_lag);
                  setTrials(preset.values.parameter_trials);
                }}
                options={[{ value: "", label: "Choose a preset…" }, ...PROTOCOL_PRESETS.map((row) => ({ value: row.id, label: row.label }))]}
              />
            </Field>

            <Field label="Dataset" htmlFor="diag-ticker">
              <Select
                id="diag-ticker"
                value={ticker}
                onChange={(event) => setTicker(event.target.value)}
                options={(assets.data?.assets ?? []).map((row) => ({ value: row.ticker, label: `${row.ticker} · ${row.is_synthetic ? "synthetic" : "real"}` }))}
              />
            </Field>

            <div className="grid grid-cols-2 gap-2">
              <Field label="Cost (bps)" htmlFor="diag-cost">
                <Input id="diag-cost" type="number" min={0} max={500} step={1} value={costBps} onChange={(event) => setCostBps(Number(event.target.value))} />
              </Field>
              <Field label="Signal lag (bars)" htmlFor="diag-lag">
                <Input id="diag-lag" type="number" min={0} max={5} step={1} value={signalLag} onChange={(event) => setSignalLag(Number(event.target.value))} />
              </Field>
            </div>

            <Field label="Parameter trials" htmlFor="diag-trials" hint="Count every configuration you evaluated, including abandoned ones.">
              <Input id="diag-trials" type="number" min={1} max={100000} step={1} value={trials} onChange={(event) => setTrials(Number(event.target.value))} />
            </Field>

            <div className="grid grid-cols-2 gap-2">
              <Field label="Train start" htmlFor="diag-train-start">
                <Input id="diag-train-start" type="date" value={trainStart} onChange={(event) => setTrainStart(event.target.value)} />
              </Field>
              <Field label="Train end" htmlFor="diag-train-end">
                <Input id="diag-train-end" type="date" value={trainEnd} onChange={(event) => setTrainEnd(event.target.value)} />
              </Field>
              <Field label="Test start" htmlFor="diag-test-start">
                <Input id="diag-test-start" type="date" value={testStart} onChange={(event) => setTestStart(event.target.value)} />
              </Field>
              <Field label="Test end" htmlFor="diag-test-end">
                <Input id="diag-test-end" type="date" value={testEnd} onChange={(event) => setTestEnd(event.target.value)} />
              </Field>
            </div>

            <CheckboxRow label="Claim an out-of-sample result" checked={statedOos} onChange={setStatedOos} />

            <Button className="w-full" onClick={run} disabled={audit.loading}>
              <Play /> {audit.loading ? "Auditing…" : "Run diagnostics"}
            </Button>
            <p className="text-[10px] leading-relaxed text-faint">
              The audit reads your declared fields and the price file. It cannot see your execution code, your research history, or data revisions.
            </p>
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-4">
          {audit.error ? <ErrorBlock message={audit.error} onRetry={run} /> : null}
          {audit.loading && !result ? <LoadingBlock label="Running deterministic checks…" /> : null}

          {result ? (
            <>
              <div className={`flex flex-wrap items-start gap-3 rounded-md border px-4 py-3 ${verdictTone}`}>
                {result.scorecard.verdict === "Blocking issues found" ? (
                  <AlertOctagon className="mt-0.5 size-4 shrink-0 text-negative" aria-hidden />
                ) : result.scorecard.verdict === "No automated red flags" ? (
                  <CheckCircle2 className="mt-0.5 size-4 shrink-0 text-positive" aria-hidden />
                ) : (
                  <AlertOctagon className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden />
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-medium text-ink">{result.scorecard.verdict}</div>
                  <p className="mt-0.5 text-[11px] leading-relaxed text-muted">{result.scorecard.verdict_detail}</p>
                  <p className="mt-1 text-[10px] text-faint">{result.scorecard.not_a_validation_score}</p>
                </div>
                <div className="flex shrink-0 flex-wrap gap-1">
                  {(Object.keys(SEVERITY_STYLE) as AuditSeverity[]).map((severity) =>
                    counts?.[severity] ? (
                      <Badge key={severity} variant={SEVERITY_STYLE[severity].badge}>
                        {counts[severity]} {SEVERITY_STYLE[severity].label.toLowerCase()}
                      </Badge>
                    ) : null,
                  )}
                  <Button variant="outline" size="sm" onClick={() => downloadJson(`quantlab-audit-${result.ticker}.json`, result)}>
                    <Download /> Export
                  </Button>
                </div>
              </div>

              <MetricStrip>
                <Metric label="Observations" value={result.sample.observations.toLocaleString()} sub={`${result.dataset.start} → ${result.dataset.end}`} />
                <Metric label="Volatility" value={pct(result.sample.annualized_volatility)} sub="daily σ × √252" />
                <Metric
                  label="Sharpe (rf=0)"
                  value={result.sample.annualized_sharpe_zero_rate === null ? "n/a" : ratio(result.sample.annualized_sharpe_zero_rate, 2)}
                  sub="in-sample only"
                />
                <Metric label="Skewness" value={result.sample.skewness === null ? "n/a" : ratio(result.sample.skewness, 2)} sub="daily returns" />
                <Metric label="Ex. kurtosis" value={result.sample.excess_kurtosis === null ? "n/a" : ratio(result.sample.excess_kurtosis, 2)} sub="normal = 0" />
                <Metric
                  label="n effective"
                  value={num(result.sample.effective_sample, 0)}
                  sub={`of ${result.sample.observations} rows`}
                  tone={result.sample.effective_sample < result.sample.observations * 0.8 ? "negative" : "neutral"}
                />
              </MetricStrip>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>Findings</CardTitle>
                      <CardDescription>Ordered by severity. Each finding quotes the evidence that triggered it.</CardDescription>
                    </div>
                    <Badge variant="outline">{result.findings.length}</Badge>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    {result.findings.length ? (
                      result.findings.map((finding) => (
                        <div key={`${finding.check}-${finding.title}`} className="border border-line bg-panel/40 p-3">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge variant={SEVERITY_STYLE[finding.severity].badge}>{SEVERITY_STYLE[finding.severity].label}</Badge>
                            <span className="text-[11px] font-medium text-ink">{finding.title}</span>
                            <span className="ml-auto text-[9px] uppercase tracking-wide text-faint">{finding.category}</span>
                          </div>
                          <p className="mt-1.5 font-mono text-[10px] leading-relaxed text-accent">{finding.evidence}</p>
                          <p className="mt-1.5 text-[11px] leading-relaxed text-muted">{finding.interpretation}</p>
                          <p className="mt-1 text-[10px] leading-relaxed text-faint">
                            <span className="text-muted">Cannot establish:</span> {finding.limitation}
                          </p>
                          <p className="mt-1 text-[10px] leading-relaxed text-faint">
                            <span className="text-muted">Suggested action:</span> {finding.action}
                          </p>
                        </div>
                      ))
                    ) : (
                      <p className="text-[11px] text-faint">No findings. That means the declared inputs passed every check — nothing more.</p>
                    )}
                  </CardContent>
                </Card>

                <div className="space-y-4">
                  <Card>
                    <CardHeader>
                      <div>
                        <CardTitle>Check register</CardTitle>
                        <CardDescription>
                          {result.scorecard.checks_passed} of {result.scorecard.checks_run} checks passed.
                        </CardDescription>
                      </div>
                      <Badge variant="outline">{result.dataset.is_synthetic ? "synthetic data" : "real data"}</Badge>
                    </CardHeader>
                    <CardContent className="p-0">
                      <TableWrap>
                        <Table>
                          <TBody>
                            {result.checks.map((row) => (
                              <TR key={row.check}>
                                <TD className="w-6">
                                  {row.passed ? (
                                    <CheckCircle2 className="size-3.5 text-positive" aria-label="passed" />
                                  ) : (
                                    <XCircle className="size-3.5 text-negative" aria-label="failed" />
                                  )}
                                </TD>
                                <TD>
                                  <span className="text-ink">{row.label}</span>
                                  <div className="text-[10px] text-faint">{row.detail}</div>
                                </TD>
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
                        <CardTitle>What no check can see</CardTitle>
                        <CardDescription>These risks are not detectable from a single price file.</CardDescription>
                      </div>
                    </CardHeader>
                    <CardContent>
                      <NoteList notes={result.undetectable_risks} title="Unverifiable by this audit" />
                    </CardContent>
                  </Card>

                  {result.selection ? (
                    <Card>
                      <CardHeader>
                        <div>
                          <CardTitle>Selection adjustment</CardTitle>
                          <CardDescription>{String(result.selection.note ?? "Computed from the trial Sharpes you supplied.")}</CardDescription>
                        </div>
                      </CardHeader>
                      <CardContent className="space-y-1.5 text-[11px]">
                        {Object.entries(result.selection)
                          .filter(([key]) => !["note", "method", "caveats", "trials"].includes(key))
                          .map(([key, value]) => (
                            <div key={key} className="flex justify-between gap-3 border-b border-line/60 pb-1">
                              <span className="text-faint">{key.replace(/_/g, " ")}</span>
                              <span className="tnum text-ink">{typeof value === "number" ? num(value, 4) : String(value)}</span>
                            </div>
                          ))}
                      </CardContent>
                    </Card>
                  ) : null}
                </div>
              </div>

              <Card>
                <CardHeader>
                  <CardTitle>Method</CardTitle>
                  <Badge variant="outline">reproducible</Badge>
                </CardHeader>
                <CardContent className="text-[10px] leading-relaxed text-faint">{result.method}</CardContent>
              </Card>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
