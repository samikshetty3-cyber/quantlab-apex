"use client";

import { Download, FileText, FlaskConical, Play } from "lucide-react";
import { useEffect, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { apiPathUrl } from "@/lib/api";
import { pct, ratio, signedPct, toneFor } from "@/lib/format";
import type { AssetList, ExperimentDetail, ExperimentListItem } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

interface CreateResponse {
  id: string;
  name: string;
  created_at: string;
}

export default function ResearchPage() {
  const [name, setName] = useState("");
  const [notes, setNotes] = useState("");
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [strategy, setStrategy] = useState("ma_crossover");
  const [start, setStart] = useState("2015-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [fastWindow, setFastWindow] = useState(20);
  const [slowWindow, setSlowWindow] = useState(100);
  const [costBps, setCostBps] = useState(10);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);

  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const experimentsQuery = useApi<{ experiments: ExperimentListItem[] }>("/v1/research/experiments");
  const detailQuery = useApi<ExperimentDetail>(selectedId ? `/v1/research/experiments/${selectedId}` : null);
  const create = useMutation<Record<string, unknown>, CreateResponse>("/v1/research/experiments");
  const assets = assetsQuery.data?.assets ?? [];

  useEffect(() => {
    if (!selectedId && experimentsQuery.data?.experiments.length) {
      setSelectedId(experimentsQuery.data.experiments[0].id);
    }
  }, [experimentsQuery.data, selectedId]);

  const submit = async () => {
    setStatus(null);
    const result = await create.run({
      name: name.trim() || `Untitled study · ${ticker} · ${strategy}`,
      notes,
      ticker,
      strategy,
      start,
      end,
      fast_window: fastWindow,
      slow_window: slowWindow,
      cost_bps: costBps,
      risk_free: 0.02,
    });
    if (result) {
      setSelectedId(result.id);
      setStatus(`Experiment ${result.id} saved with its parameter set and result exports.`);
      experimentsQuery.reload();
    }
  };

  const detail = detailQuery.data;
  const experiments = experimentsQuery.data?.experiments ?? [];

  return (
    <div>
      <PageHeader
        eyebrow="Platform · Reproducible experiments"
        title="Research Studio"
        description="Persist experiment parameters, performance summaries, and the full equity path in SQLite, then export the results as CSV or a Markdown methodology report. Saved studies are reproducible from their recorded parameters and seed-free deterministic dataset."
        actions={<Badge variant="outline">SQLite persistence</Badge>}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[330px_1fr]">
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>New experiment</CardTitle>
            <FlaskConical className="size-4 text-faint" aria-hidden />
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Study name" htmlFor="res-name">
              <Input id="res-name" value={name} maxLength={200} placeholder="e.g. Trend following baseline" onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Asset" htmlFor="res-asset">
              <AssetSelect id="res-asset" assets={assets} value={ticker} onChange={setTicker} />
            </Field>
            <Field label="Strategy" htmlFor="res-strategy">
              <Select
                id="res-strategy"
                value={strategy}
                onChange={(e) => setStrategy(e.target.value)}
                options={[
                  { value: "ma_crossover", label: "Moving-average crossover" },
                  { value: "momentum", label: "Time-series momentum" },
                  { value: "mean_reversion", label: "Mean reversion" },
                  { value: "buy_hold", label: "Buy & hold" },
                ]}
              />
            </Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Start" htmlFor="res-start">
                <Input id="res-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
              </Field>
              <Field label="End" htmlFor="res-end">
                <Input id="res-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
              </Field>
            </div>
            {strategy === "ma_crossover" ? (
              <div className="grid grid-cols-2 gap-2">
                <Field label="Fast window" htmlFor="res-fast">
                  <Input id="res-fast" type="number" min={2} max={500} value={fastWindow} onChange={(e) => setFastWindow(Number(e.target.value))} />
                </Field>
                <Field label="Slow window" htmlFor="res-slow">
                  <Input id="res-slow" type="number" min={3} max={500} value={slowWindow} onChange={(e) => setSlowWindow(Number(e.target.value))} />
                </Field>
              </div>
            ) : null}
            <Field label="Cost (bps)" htmlFor="res-cost">
              <Input id="res-cost" type="number" min={0} max={500} value={costBps} onChange={(e) => setCostBps(Number(e.target.value))} />
            </Field>
            <Field label="Notes" htmlFor="res-notes" hint="Stored with the experiment record (max 5,000 chars).">
              <textarea
                id="res-notes"
                value={notes}
                maxLength={5000}
                onChange={(e) => setNotes(e.target.value)}
                rows={3}
                className="focus-ring w-full resize-y rounded-sm border border-line bg-input px-2.5 py-2 text-[11px] text-ink placeholder:text-faint"
                placeholder="Hypothesis, sample caveats, next steps…"
              />
            </Field>
            <Button className="w-full" onClick={submit} disabled={create.loading || start > end}>
              <Play /> {create.loading ? "Running & saving…" : "Run experiment"}
            </Button>
            {status ? (
              <p className="border border-positive/40 bg-positive/10 px-2.5 py-2 text-[10px] leading-relaxed text-positive">{status}</p>
            ) : null}
            {create.error ? <ErrorBlock message={create.error} /> : null}
            <p className="border-t border-line pt-2 text-[10px] leading-relaxed text-faint">
              The execution endpoint is identical to the Backtesting module. Parameters, metrics, and the equity path
              are written locally; no data leaves your machine.
            </p>
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Saved experiments</CardTitle>
                <CardDescription>Newest first. Select a row to inspect and download its outputs.</CardDescription>
              </div>
              <Badge variant="outline">{experiments.length} saved</Badge>
            </CardHeader>
            <CardContent className="p-0">
              {experimentsQuery.error ? (
                <div className="p-4"><ErrorBlock message={experimentsQuery.error} onRetry={experimentsQuery.reload} /></div>
              ) : experimentsQuery.loading && !experiments.length ? (
                <div className="p-4"><LoadingBlock label="Reading experiment store…" /></div>
              ) : experiments.length ? (
                <TableWrap className="max-h-[300px] overflow-y-auto">
                  <Table>
                    <THead className="sticky top-0 bg-surface">
                      <tr>
                        <TH>Name</TH>
                        <TH>Asset</TH>
                        <TH>Strategy</TH>
                        <THRight>Total return</THRight>
                        <THRight>Sharpe</THRight>
                        <THRight>Max DD</THRight>
                        <TH>Created (UTC)</TH>
                      </tr>
                    </THead>
                    <TBody>
                      {experiments.map((row) => (
                        <TR
                          key={row.id}
                          className={`cursor-pointer hover:bg-accent-soft ${selectedId === row.id ? "bg-accent-soft" : ""}`}
                          onClick={() => setSelectedId(row.id)}
                        >
                          <TD className="max-w-[220px] truncate text-ink">{row.name}</TD>
                          <TD className="font-mono text-[10px]">{row.ticker}</TD>
                          <TD>{row.strategy_label ?? row.strategy}</TD>
                          <TDRight className={(row.metrics?.total_return ?? 0) >= 0 ? "text-positive" : "text-negative"}>
                            {signedPct(row.metrics?.total_return)}
                          </TDRight>
                          <TDRight>{ratio(row.metrics?.sharpe_ratio)}</TDRight>
                          <TDRight className="text-negative">{pct(row.metrics?.max_drawdown)}</TDRight>
                          <TD className="text-[10px] text-faint">{row.created_at.slice(0, 19).replace("T", " ")}</TD>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              ) : (
                <div className="px-4 py-10 text-center text-[11px] text-faint">
                  No experiments yet. Run one from the form to create a persistent, reproducible record.
                </div>
              )}
            </CardContent>
          </Card>

          {detailQuery.error ? <ErrorBlock message={detailQuery.error} onRetry={detailQuery.reload} /> : null}
          {selectedId && !detail && detailQuery.loading ? <LoadingBlock label="Loading experiment record…" /> : null}

          {detail ? (
            <>
              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>{detail.name}</CardTitle>
                    <CardDescription>
                      {detail.ticker} · {detail.summary.strategy_label} · {detail.start_date} → {detail.end_date} ·{" "}
                      {detail.created_at.slice(0, 19).replace("T", " ")} UTC
                    </CardDescription>
                  </div>
                  <div className="flex gap-2">
                    <Button variant="secondary" size="sm" asChild>
                      <a href={apiPathUrl(detail.results_csv_url)} download>
                        <Download /> Results CSV
                      </a>
                    </Button>
                    <Button variant="secondary" size="sm" asChild>
                      <a href={apiPathUrl(detail.report_url)} download>
                        <FileText /> Methodology report
                      </a>
                    </Button>
                  </div>
                </CardHeader>
                {detail.metrics ? (
                  <CardContent className="pt-3">
                    <MetricStrip className="border-0 bg-transparent p-0">
                      <Metric label="Total return" value={signedPct(detail.metrics.total_return)} tone={toneFor(detail.metrics.total_return)} />
                      <Metric label="CAGR" value={signedPct(detail.metrics.annualized_return)} tone={toneFor(detail.metrics.annualized_return)} />
                      <Metric label="Volatility" value={pct(detail.metrics.annualized_volatility)} />
                      <Metric label="Sharpe" value={ratio(detail.metrics.sharpe_ratio)} />
                      <Metric label="Max drawdown" value={pct(detail.metrics.max_drawdown)} tone="negative" />
                      <Metric label="Trades" value={String(detail.summary.num_trades)} sub={`exposure ${pct(detail.summary.exposure, 1)}`} />
                    </MetricStrip>
                  </CardContent>
                ) : null}
                <CardContent className="grid gap-4 border-t border-line pt-3 md:grid-cols-2">
                  <div>
                    <div className="label-caps mb-1.5">Recorded parameters</div>
                    <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[10px]">
                      {Object.entries(detail.params).map(([key, value]) => (
                        <div key={key} className="flex items-baseline justify-between gap-2 border-b border-line/60 py-1">
                          <span className="text-faint">{key}</span>
                          <span className="tnum text-ink">{typeof value === "number" ? value.toFixed(4).replace(/\.?0+$/, "") : String(value)}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                  <div className="space-y-2">
                    <div className="label-caps">Study notes</div>
                    <p className="whitespace-pre-wrap text-[11px] leading-relaxed text-muted">
                      {detail.notes || "No notes recorded for this experiment."}
                    </p>
                    <div className="text-[10px] text-faint">
                      Benchmark: {detail.summary.benchmark_ticker} · cost drag {pct(detail.summary.cost_drag_annualized)}/yr ·
                      annualized turnover {ratio(detail.summary.turnover.annualized)}
                    </div>
                  </div>
                </CardContent>
                {detail.summary.data_notice ? (
                  <DataProvenance notice={detail.summary.data_notice} dataset={detail.summary.dataset ?? undefined} />
                ) : null}
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Reproducibility & limitations</CardTitle>
                  <Badge variant="outline">id {detail.id}</Badge>
                </CardHeader>
                <CardContent>
                  <NoteList
                    notes={[
                      "Parameters, ticker, date window, and dataset identifier are persisted; rerunning the same configuration against the bundled deterministic dataset reproduces the results.",
                      "The results CSV contains date, close, strategy equity, benchmark equity, strategy drawdown, and position for every session.",
                      "The Markdown report records data provenance, formulas, parameters, performance metrics, and limitations.",
                      ...(detail.summary.assumptions ?? []),
                    ]}
                  />
                  <p className="mt-3 border-t border-line pt-2 text-[10px] text-faint">
                    Saved experiments live in `backend/var/quantlab.db`. The store is local and unauthenticated; do not
                    expose the API publicly without adding access control.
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
