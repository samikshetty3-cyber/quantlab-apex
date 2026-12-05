"use client";

import { Download, GitBranch, Play, RotateCcw, SkipForward, ZoomIn, ZoomOut } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { downloadJson } from "@/lib/download";
import { num, pct, ratio } from "@/lib/format";
import type { NetworkComparison, NetworkPresetList, NetworkResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const NODE_FILL = {
  cleared: "#3dd6e8",
  threshold: "#e0b44c",
  failed: "#f2777f",
};

export default function SystemicRiskPage() {
  const presets = useApi<NetworkPresetList>("/v1/network/presets");
  const simulate = useMutation<Record<string, unknown>, NetworkResult>("/v1/network/simulate");
  const compare = useMutation<Record<string, unknown>, NetworkComparison>("/v1/network/compare");

  const [presetId, setPresetId] = useState("ring-6");
  const [creditShock, setCreditShock] = useState(30);
  const [equityShock, setEquityShock] = useState(0);
  const [lgd, setLgd] = useState(0.6);
  const [model, setModel] = useState("clearing");
  const [zoom, setZoom] = useState(1);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [playRound, setPlayRound] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);

  const buildRequest = () => {
    const shock: Record<string, number> = {};
    if (creditShock > 0) shock.credit = -creditShock / 100;
    if (equityShock > 0) shock.equity = -equityShock / 100;
    return { preset: presetId, shock, lgd, model };
  };

  const run = () => {
    setPlayRound(null);
    setPlaying(false);
    void simulate.run(buildRequest());
  };

  useEffect(() => {
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = simulate.data;
  const rounds = result?.contagion.rounds ?? [];

  useEffect(() => {
    if (!playing || !rounds.length) return;
    const timer = window.setInterval(() => {
      setPlayRound((current) => {
        const next = (current ?? -1) + 1;
        if (next >= rounds.length - 1) {
          window.clearInterval(timer);
          setPlaying(false);
          return rounds.length - 1;
        }
        return next;
      });
    }, 900);
    return () => window.clearInterval(timer);
  }, [playing, rounds.length]);

  const activeThresholdIds = useMemo(() => {
    if (!result) return new Set<string>();
    if (playRound === null) return new Set(result.contagion.default_ids);
    return new Set(rounds[playRound]?.cumulative_default_ids ?? []);
  }, [result, playRound, rounds]);

  const selected = result?.network.nodes.find((node) => node.id === selectedId) ?? null;
  const preset = presets.data?.presets.find((row) => row.id === presetId);
  const maxWeightedOut = Math.max(1, ...(result?.network.nodes.map((node) => node.weighted_out) ?? [1]));

  const statusOf = (id: string, clearingDefault: boolean) => {
    if (clearingDefault) return "failed" as const;
    if (activeThresholdIds.has(id)) return "threshold" as const;
    return "cleared" as const;
  };

  return (
    <div>
      <PageHeader
        eyebrow="Module · Systemic risk"
        title="Systemic Risk Laboratory"
        description="Hypothetical financial networks with Eisenberg–Noe clearing and round-by-round threshold contagion. Every exposure is a parameter you set; no real interbank data is bundled, inferred, or implied. The models show how mechanics work, not how a real crisis would unfold."
        actions={
          <>
            <Badge variant="warning">hypothetical networks</Badge>
            <Badge variant="outline">no real exposures</Badge>
          </>
        }
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[290px_1fr]">
        <Card className="h-fit">
          <CardHeader>
            <CardTitle>Network and shock</CardTitle>
            <GitBranch className="size-4 text-accent" aria-hidden />
          </CardHeader>
          <CardContent className="space-y-3">
            <Field label="Topology preset" htmlFor="net-preset">
              <Select
                id="net-preset"
                value={presetId}
                onChange={(event) => {
                  setPresetId(event.target.value);
                  setSelectedId(null);
                }}
                options={(presets.data?.presets ?? []).map((row) => ({ value: row.id, label: `${row.label} · ${row.nodes}n` }))}
              />
            </Field>
            <Field label="Model emphasis" htmlFor="net-model" hint="Both models always run; this selects the headline emphasis.">
              <Select
                id="net-model"
                value={model}
                onChange={(event) => setModel(event.target.value)}
                options={[
                  { value: "clearing", label: "Clearing payments" },
                  { value: "threshold", label: "Threshold contagion" },
                ]}
              />
            </Field>

            <div className="space-y-1.5">
              <div className="label-caps flex items-center justify-between">
                <span>Credit shock</span>
                <span className="tnum text-negative">−{creditShock}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={creditShock}
                onChange={(event) => setCreditShock(Number(event.target.value))}
                aria-label="Credit asset shock magnitude in percent"
                className="w-full accent-[var(--color-accent)]"
              />
            </div>
            <div className="space-y-1.5">
              <div className="label-caps flex items-center justify-between">
                <span>Equity shock</span>
                <span className="tnum text-negative">−{equityShock}%</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={equityShock}
                onChange={(event) => setEquityShock(Number(event.target.value))}
                aria-label="Equity asset shock magnitude in percent"
                className="w-full accent-[var(--color-accent)]"
              />
            </div>
            <div className="space-y-1.5">
              <div className="label-caps flex items-center justify-between">
                <span>Loss given default</span>
                <span className="tnum">{pct(lgd, 0)}</span>
              </div>
              <input
                type="range"
                min={0}
                max={100}
                step={5}
                value={Math.round(lgd * 100)}
                onChange={(event) => setLgd(Number(event.target.value) / 100)}
                aria-label="Loss given default in percent"
                className="w-full accent-[var(--color-accent)]"
              />
            </div>

            <div className="flex gap-2">
              <Button className="flex-1" onClick={run} disabled={simulate.loading}>
                <Play /> {simulate.loading ? "Solving…" : "Run simulation"}
              </Button>
              <Button
                variant="outline"
                onClick={() => {
                  setCreditShock(30);
                  setEquityShock(0);
                  setLgd(0.6);
                  setPlayRound(null);
                  setSelectedId(null);
                }}
                aria-label="Reset shock parameters"
              >
                <RotateCcw />
              </Button>
            </div>

            {preset ? (
              <div className="border-t border-line pt-3 text-[10px] leading-relaxed text-faint">
                <p className="text-muted">{preset.description}</p>
                <p className="mt-1.5 border-l border-accent/40 pl-2 text-faint">Analytic check: {preset.check}</p>
              </div>
            ) : null}
          </CardContent>
        </Card>

        <div className="min-w-0 space-y-4">
          {simulate.error ? <ErrorBlock message={simulate.error} onRetry={run} /> : null}
          {simulate.loading && !result ? <LoadingBlock label="Iterating the clearing fixed point…" /> : null}

          {result ? (
            <>
              <div className="flex flex-wrap items-center gap-2 rounded-md border border-warning/30 bg-warning/5 px-3 py-2 text-[10px] leading-relaxed text-muted">
                <Badge variant="warning">hypothetical</Badge>
                <span className="min-w-0 flex-1">{result.notice}</span>
                <Button variant="outline" size="sm" onClick={() => downloadJson("quantlab-systemic-risk.json", result)}>
                  <Download /> Export
                </Button>
              </div>

              <MetricStrip>
                <Metric label="Institutions" value={result.system_metrics.institution_count} sub={`${result.system_metrics.edge_count} directed exposures`} />
                <Metric
                  label="Defaults"
                  value={result.clearing.default_count}
                  tone={result.clearing.default_count ? "negative" : "positive"}
                  sub={`${result.clearing.iterations} iterations`}
                />
                <Metric
                  label="Shortfall"
                  value={pct(result.clearing.shortfall_ratio, 1)}
                  tone={result.clearing.shortfall_ratio > 0 ? "negative" : "positive"}
                  sub="of nominal liabilities"
                />
                <Metric
                  label="Contagion"
                  value={result.contagion.default_count}
                  tone={result.contagion.default_count ? "accent" : "positive"}
                  sub={`${rounds.length} round${rounds.length === 1 ? "" : "s"}`}
                />
                <Metric
                  label="Asset loss"
                  value={num(result.system_metrics.aggregate_asset_loss, 0)}
                  sub={`of ${num(result.system_metrics.total_external_assets, 0)} external assets`}
                />
                <Metric
                  label="Exposure HHI"
                  value={ratio(result.system_metrics.hhi_outgoing_exposure, 3)}
                  sub={`top-5 share ${pct(result.system_metrics.top5_outgoing_share, 0)}`}
                />
              </MetricStrip>

              <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1.5fr_1fr]">
                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>{result.network.label}</CardTitle>
                      <CardDescription>
                        Node colour: cyan = solvent, amber = defaulted under threshold contagion, red = clearing shortfall.
                        Arrow width scales with exposure; fading arrows mean partial payment.
                      </CardDescription>
                    </div>
                    <div className="flex items-center gap-1">
                      <Button variant="outline" size="sm" onClick={() => setZoom((z) => Math.min(2.4, z + 0.2))} aria-label="Zoom in">
                        <ZoomIn />
                      </Button>
                      <Button variant="outline" size="sm" onClick={() => setZoom((z) => Math.max(1, z - 0.2))} aria-label="Zoom out">
                        <ZoomOut />
                      </Button>
                    </div>
                  </CardHeader>
                  <CardContent className="pt-2">
                    <svg
                      viewBox={`${50 - 50 / zoom} ${50 - 50 / zoom} ${100 / zoom} ${100 / zoom}`}
                      className="h-[360px] w-full"
                      role="img"
                      aria-label={`Network of ${result.network.nodes.length} hypothetical institutions with ${result.clearing.default_count} clearing defaults and ${result.contagion.default_count} threshold defaults`}
                    >
                      <defs>
                        <marker
                          id="arrow"
                          viewBox="0 0 10 10"
                          refX="9"
                          refY="5"
                          markerWidth="5"
                          markerHeight="5"
                          markerUnits="userSpaceOnUse"
                          orient="auto-start-reverse"
                        >
                          <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
                        </marker>
                      </defs>
                      {result.network.edges.map((edge) => {
                        const source = result.network.nodes.find((node) => node.id === edge.source);
                        const target = result.network.nodes.find((node) => node.id === edge.target);
                        if (!source || !target) return null;
                        const active =
                          activeThresholdIds.has(edge.source) || activeThresholdIds.has(edge.target) || source.default_clearing || target.default_clearing;
                        return (
                          <line
                            key={`${edge.source}-${edge.target}`}
                            x1={source.x * 100}
                            y1={source.y * 100}
                            x2={target.x * 100}
                            y2={target.y * 100}
                            stroke={edge.payment_ratio < 0.999 ? NODE_FILL.failed : active ? NODE_FILL.threshold : "#3b5570"}
                            strokeWidth={0.4 + (edge.amount / Math.max(1, result.graph.total_interbank_exposure)) * 12}
                            strokeOpacity={edge.payment_ratio < 0.999 ? 0.9 : active ? 0.75 : 0.35}
                            markerEnd="url(#arrow)"
                          />
                        );
                      })}
                      {result.network.nodes.map((node) => {
                        const status = statusOf(node.id, node.default_clearing);
                        return (
                          <g
                            key={node.id}
                            onClick={() => setSelectedId(node.id)}
                            onKeyDown={(event) => {
                              if (event.key === "Enter" || event.key === " ") setSelectedId(node.id);
                            }}
                            tabIndex={0}
                            role="button"
                            aria-label={`Inspect ${node.name}`}
                            className="cursor-pointer outline-none"
                          >
                            <circle
                              cx={node.x * 100}
                              cy={node.y * 100}
                              r={3.1 + (node.weighted_out / maxWeightedOut) * 1.6}
                              fill={NODE_FILL[status]}
                              fillOpacity={0.22}
                              stroke={NODE_FILL[status]}
                              strokeWidth={selectedId === node.id ? 0.9 : 0.45}
                            />
                            <text x={node.x * 100} y={node.y * 100 + 0.9} textAnchor="middle" fontSize={2.4} fill="#e7eef7" className="pointer-events-none">
                              {node.id}
                            </text>
                          </g>
                        );
                      })}
                    </svg>
                    <div className="mt-2 flex flex-wrap items-center gap-2 border-t border-line pt-2 text-[10px] text-faint">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => {
                          setPlayRound(0);
                          setPlaying(true);
                        }}
                        disabled={playing || rounds.length === 0}
                      >
                        <Play /> {playing ? "Playing…" : "Replay contagion"}
                      </Button>
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => setPlayRound((current) => Math.min(rounds.length - 1, (current ?? -1) + 1))}
                        disabled={rounds.length === 0}
                      >
                        <SkipForward /> Step
                      </Button>
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => {
                          setPlayRound(null);
                          setPlaying(false);
                        }}
                      >
                        Final state
                      </Button>
                      <span className="ml-auto">
                        {playRound === null
                          ? "Showing the resolved network"
                          : `Round ${playRound + 1} of ${rounds.length}: ${activeThresholdIds.size} cumulative defaults`}
                      </span>
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>Node inspector</CardTitle>
                      <CardDescription>Select a node in the graph or the table.</CardDescription>
                    </div>
                    {selected ? <Badge variant={selected.default_clearing ? "negative" : "accent"}>{selected.id}</Badge> : null}
                  </CardHeader>
                  <CardContent className="text-[11px]">
                    {selected ? (
                      <div className="space-y-2">
                        <p className="text-ink">{selected.name}</p>
                        <dl className="space-y-1.5">
                          {[
                            ["External assets", `${num(selected.external_assets, 0)} → ${num(selected.external_assets_after_shock, 0)}`],
                            ["Outside liabilities", num(selected.external_liabilities, 0)],
                            ["Capital buffer", num(selected.capital_buffer_before_shock, 0)],
                            ["Total liabilities", num(selected.total_liabilities, 0)],
                            ["Clearing payment", num(selected.payments, 0)],
                            ["Payment ratio", pct(selected.payment_ratio, 1)],
                            ["Shortfall", num(selected.shortfall, 0)],
                            ["Credit losses", num(selected.credit_losses, 0)],
                            ["Eigenvector centrality", ratio(selected.eigenvector_centrality, 4)],
                            ["Betweenness", ratio(selected.betweenness_centrality, 4)],
                            ["Weighted out / in", `${num(selected.weighted_out, 0)} / ${num(selected.weighted_in, 0)}`],
                          ].map(([label, value]) => (
                            <div key={label} className="flex items-baseline justify-between gap-3 border-b border-line/60 pb-1">
                              <dt className="text-faint">{label}</dt>
                              <dd className="tnum text-ink">{value}</dd>
                            </div>
                          ))}
                        </dl>
                        <div className="flex flex-wrap gap-1 pt-1">
                          {Object.entries(selected.asset_class_exposures)
                            .filter(([, weight]) => weight > 0)
                            .map(([asset, weight]) => (
                              <Badge key={asset} variant="outline">
                                {asset} {pct(weight, 0)}
                              </Badge>
                            ))}
                        </div>
                      </div>
                    ) : (
                      <p className="text-faint">No node selected. Click a circle to inspect its balance sheet and centrality.</p>
                    )}
                  </CardContent>
                </Card>
              </div>

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Institution balance sheets and clearing outcome</CardTitle>
                    <CardDescription>
                      Payments are pro-rata across each node&apos;s creditors. A ratio below 100% means the node cannot meet its nominal obligations.
                    </CardDescription>
                  </div>
                  <Badge variant="outline">{result.clearing.converged ? "fixed point converged" : "did not converge"}</Badge>
                </CardHeader>
                <CardContent className="p-0">
                  <TableWrap>
                    <Table>
                      <THead>
                        <tr>
                          <TH>Node</TH>
                          <THRight>Assets</THRight>
                          <THRight>Liabilities</THRight>
                          <THRight>Payment</THRight>
                          <THRight>Ratio</THRight>
                          <THRight>Shortfall</THRight>
                          <THRight>Creditor losses</THRight>
                          <THRight>Centrality</THRight>
                        </tr>
                      </THead>
                      <TBody>
                        {result.network.nodes.map((node) => (
                          <TR key={node.id} className={selectedId === node.id ? "bg-elevated" : undefined}>
                            <TD>
                              <button type="button" className="focus-ring text-left text-ink hover:text-accent" onClick={() => setSelectedId(node.id)}>
                                {node.id}
                              </button>
                            </TD>
                            <TDRight>{num(node.external_assets_after_shock, 0)}</TDRight>
                            <TDRight>{num(node.total_liabilities, 0)}</TDRight>
                            <TDRight>{num(node.payments, 0)}</TDRight>
                            <TDRight className={node.payment_ratio < 0.999 ? "text-negative" : "text-positive"}>{pct(node.payment_ratio, 1)}</TDRight>
                            <TDRight className={node.shortfall > 0 ? "text-negative" : ""}>{num(node.shortfall, 0)}</TDRight>
                            <TDRight>{num(node.credit_losses, 0)}</TDRight>
                            <TDRight>{ratio(node.eigenvector_centrality, 3)}</TDRight>
                          </TR>
                        ))}
                      </TBody>
                    </Table>
                  </TableWrap>
                </CardContent>
              </Card>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>Contagion rounds</CardTitle>
                      <CardDescription>{result.contagion.method}</CardDescription>
                    </div>
                  </CardHeader>
                  <CardContent className="p-0">
                    <TableWrap>
                      <Table>
                        <THead>
                          <tr>
                            <THRight>Round</THRight>
                            <TH>New defaults</TH>
                            <THRight>Cumulative</THRight>
                            <THRight>Credit losses</THRight>
                          </tr>
                        </THead>
                        <TBody>
                          {rounds.length ? (
                            rounds.map((row) => (
                              <TR key={row.round}>
                                <TDRight>{row.round}</TDRight>
                                <TD className="text-ink">{row.new_default_ids.join(", ") || "—"}</TD>
                                <TDRight>{row.cumulative_default_count}</TDRight>
                                <TDRight>{num(row.total_credit_losses, 0)}</TDRight>
                              </TR>
                            ))
                          ) : (
                            <TR>
                              <TD colSpan={4} className="text-faint">
                                No round was recorded.
                              </TD>
                            </TR>
                          )}
                        </TBody>
                      </Table>
                    </TableWrap>
                    <p className="border-t border-line px-4 py-2 text-[10px] leading-relaxed text-faint">
                      {result.contagion.resolved
                        ? "The cascade reached a fixed point: no further defaults were triggered."
                        : "The cascade hit the configured round limit and may be incomplete."}
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <div>
                      <CardTitle>Topology comparison</CardTitle>
                      <CardDescription>Apply the same shock and loss-given-default to every preset.</CardDescription>
                    </div>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={compare.loading}
                      onClick={() => void compare.run({ ...buildRequest() })}
                    >
                      {compare.loading ? "Running…" : "Compare"}
                    </Button>
                  </CardHeader>
                  <CardContent className="p-0">
                    {compare.error ? (
                      <div className="p-3">
                        <ErrorBlock message={compare.error} />
                      </div>
                    ) : null}
                    {compare.data ? (
                      <>
                        <TableWrap>
                          <Table>
                            <THead>
                              <tr>
                                <TH>Topology</TH>
                                <THRight>Nodes</THRight>
                                <THRight>Density</THRight>
                                <THRight>Defaults</THRight>
                                <THRight>Shortfall</THRight>
                                <THRight>Rounds</THRight>
                              </tr>
                            </THead>
                            <TBody>
                              {compare.data.rows.map((row) => (
                                <TR key={row.preset}>
                                  <TD className="text-ink">{row.label}</TD>
                                  <TDRight>{row.institutions}</TDRight>
                                  <TDRight>{ratio(row.density, 2)}</TDRight>
                                  <TDRight className={row.clearing_defaults ? "text-negative" : "text-positive"}>{row.clearing_defaults}</TDRight>
                                  <TDRight>{pct(row.clearing_shortfall_ratio, 1)}</TDRight>
                                  <TDRight>{row.threshold_rounds}</TDRight>
                                </TR>
                              ))}
                            </TBody>
                          </Table>
                        </TableWrap>
                        <div className="border-t border-line px-4 py-2 text-[10px] leading-relaxed text-faint">
                          {compare.data.caveats.join(" ")}
                        </div>
                      </>
                    ) : (
                      <p className="px-4 py-6 text-[11px] text-faint">
                        Run the comparison to see how the same shock travels through a ring, a star, a chain, and a core–periphery market.
                      </p>
                    )}
                  </CardContent>
                </Card>
              </div>

              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader>
                    <CardTitle>Model mechanics</CardTitle>
                    <Badge variant="outline">documented formulas</Badge>
                  </CardHeader>
                  <CardContent className="space-y-3 text-[11px] leading-relaxed text-muted">
                    <div>
                      <div className="label-caps mb-1">Eisenberg–Noe clearing</div>
                      <p className="font-mono text-[10px] text-accent">p = min(p̄, a + Πᵀp)</p>
                      <p className="mt-1 text-[10px] text-faint">{result.clearing.method}</p>
                    </div>
                    <div>
                      <div className="label-caps mb-1">Threshold contagion</div>
                      <p className="font-mono text-[10px] text-accent">default if Σⱼ∈D Lⱼᵢ · LGD &gt; aᵢ − dᵢ</p>
                      <p className="mt-1 text-[10px] text-faint">{result.contagion.method}</p>
                    </div>
                    <NoteList notes={result.notes} />
                  </CardContent>
                </Card>
                <Card>
                  <CardHeader>
                    <CardTitle>Why this cannot predict a crisis</CardTitle>
                    <Badge variant="warning">read before citing</Badge>
                  </CardHeader>
                  <CardContent>
                    <NoteList notes={result.assumptions} />
                  </CardContent>
                </Card>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
