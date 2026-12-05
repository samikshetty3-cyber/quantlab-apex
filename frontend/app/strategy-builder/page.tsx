"use client";

import type { Data } from "plotly.js";
import { Download, FolderOpen, Play, Plus, Redo2, Save, Trash2, Undo2, Upload, Workflow as WorkflowIcon } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { downloadJson } from "@/lib/download";
import { num, pct, ratio } from "@/lib/format";
import type {
  WorkflowCatalogue,
  WorkflowDefinition,
  WorkflowEdge,
  WorkflowExample,
  WorkflowNode,
  WorkflowRunResult,
  WorkflowValidation,
} from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const STORAGE_KEY = "quantlab.workflow.v1";
const NODE_WIDTH = 150;
const NODE_HEIGHT = 58;

const DEFAULT_WORKFLOW: WorkflowDefinition = {
  name: "Moving-average crossover",
  nodes: [
    { id: "src", type: "source", params: { ticker: "QLX-ALPHA" }, x: 30, y: 60 },
    { id: "fast", type: "sma", params: { window: 20 }, x: 240, y: 20 },
    { id: "slow", type: "sma", params: { window: 100 }, x: 240, y: 110 },
    { id: "sig", type: "signal", params: { rule: "cross_above", threshold: 0 }, x: 450, y: 65 },
    { id: "bt", type: "backtest", params: { cost_bps: 10, risk_free: 0.02 }, x: 660, y: 65 },
  ],
  edges: [
    { source: "src", source_port: "prices", target: "fast", target_port: "prices" },
    { source: "src", source_port: "prices", target: "slow", target_port: "prices" },
    { source: "fast", source_port: "value", target: "sig", target_port: "left" },
    { source: "slow", source_port: "value", target: "sig", target_port: "right" },
    { source: "sig", source_port: "signal", target: "bt", target_port: "signal" },
    { source: "src", source_port: "prices", target: "bt", target_port: "prices" },
  ],
};

function clone(workflow: WorkflowDefinition): WorkflowDefinition {
  return JSON.parse(JSON.stringify(workflow)) as WorkflowDefinition;
}

function nextNodeId(nodes: WorkflowNode[]): string {
  let index = nodes.length + 1;
  while (nodes.some((node) => node.id === `n${index}`)) index += 1;
  return `n${index}`;
}

export default function StrategyBuilderPage() {
  const catalogue = useApi<WorkflowCatalogue>("/v1/workflows/catalogue");
  const examples = useApi<{ examples: WorkflowExample[]; notice: string }>("/v1/workflows/examples");
  const validate = useMutation<Record<string, unknown>, WorkflowValidation>("/v1/workflows/validate");
  const execute = useMutation<Record<string, unknown>, WorkflowRunResult>("/v1/workflows/run");

  const [workflow, setWorkflow] = useState<WorkflowDefinition>(clone(DEFAULT_WORKFLOW));
  const [history, setHistory] = useState<WorkflowDefinition[]>([]);
  const [future, setFuture] = useState<WorkflowDefinition[]>([]);
  const [selectedNode, setSelectedNode] = useState<string | null>("sig");
  const [newType, setNewType] = useState("sma");
  const [sourceId, setSourceId] = useState("src");
  const [sourcePort, setSourcePort] = useState("prices");
  const [targetId, setTargetId] = useState("bt");
  const [targetPort, setTargetPort] = useState("prices");
  const [importOpen, setImportOpen] = useState(false);
  const [importText, setImportText] = useState("");
  const [importError, setImportError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  const commit = useCallback(
    (next: WorkflowDefinition) => {
      setHistory((stack) => [...stack.slice(-30), clone(workflow)]);
      setFuture([]);
      setWorkflow(next);
    },
    [workflow],
  );

  const updateParams = useCallback((nodeId: string, key: string, value: unknown) => {
    setWorkflow((current) => ({
      ...current,
      nodes: current.nodes.map((node) => (node.id === nodeId ? { ...node, params: { ...node.params, [key]: value } } : node)),
    }));
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void validate.run(workflow as unknown as Record<string, unknown>);
    }, 450);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workflow]);

  useEffect(() => {
    void execute.run(clone(DEFAULT_WORKFLOW) as unknown as Record<string, unknown>);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const nodeTypes = catalogue.data?.node_types ?? [];
  const typeById = useMemo(() => new Map(nodeTypes.map((spec) => [spec.type, spec])), [nodeTypes]);
  const validation = validate.data;
  const result = execute.data;

  const sourceSpec = typeById.get(workflow.nodes.find((node) => node.id === sourceId)?.type ?? "");
  const targetSpec = typeById.get(workflow.nodes.find((node) => node.id === targetId)?.type ?? "");

  const addNode = () => {
    const spec = typeById.get(newType);
    if (!spec) return;
    const id = nextNodeId(workflow.nodes);
    const params: Record<string, unknown> = {};
    for (const [key, rule] of Object.entries(spec.params)) params[key] = rule.default;
    const x = 30 + (workflow.nodes.length % 4) * 210;
    const y = 20 + Math.floor(workflow.nodes.length / 4) * 90;
    commit({ ...workflow, nodes: [...workflow.nodes, { id, type: newType, params, x, y }] });
    setSelectedNode(id);
  };

  const removeNode = (id: string) => {
    commit({
      ...workflow,
      nodes: workflow.nodes.filter((node) => node.id !== id),
      edges: workflow.edges.filter((edge) => edge.source !== id && edge.target !== id),
    });
    if (selectedNode === id) setSelectedNode(null);
  };

  const addEdge = () => {
    if (!sourceId || !targetId || !sourcePort || !targetPort) return;
    const edge: WorkflowEdge = { source: sourceId, source_port: sourcePort, target: targetId, target_port: targetPort };
    commit({ ...workflow, edges: [...workflow.edges, edge] });
  };

  const undo = () => {
    if (!history.length) return;
    const previous = history[history.length - 1];
    setHistory(history.slice(0, -1));
    setFuture([clone(workflow), ...future]);
    setWorkflow(previous);
  };

  const redo = () => {
    if (!future.length) return;
    const [next, ...rest] = future;
    setHistory([...history, clone(workflow)]);
    setFuture(rest);
    setWorkflow(next);
  };

  const loadExample = (id: string) => {
    const example = examples.data?.examples.find((row) => row.id === id);
    if (!example) return;
    commit(clone(example.workflow));
    setSelectedNode(null);
    void execute.run(clone(example.workflow) as unknown as Record<string, unknown>);
  };

  const saveLocal = () => {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(workflow));
    setSaved(true);
    window.setTimeout(() => setSaved(false), 1600);
  };

  const loadLocal = () => {
    const raw = window.localStorage.getItem(STORAGE_KEY);
    if (!raw) return;
    try {
      const parsed = JSON.parse(raw) as WorkflowDefinition;
      commit(parsed);
    } catch {
      // Ignore a corrupt local entry rather than replacing the editor state.
    }
  };

  const applyImport = () => {
    try {
      const parsed = JSON.parse(importText) as WorkflowDefinition;
      if (!Array.isArray(parsed.nodes) || !Array.isArray(parsed.edges)) throw new Error("Workflow needs nodes and edges arrays.");
      commit({ name: parsed.name || "Imported workflow", nodes: parsed.nodes, edges: parsed.edges });
      setImportOpen(false);
      setImportError(null);
    } catch (error) {
      setImportError(error instanceof Error ? error.message : "Invalid JSON.");
    }
  };

  const traces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "Strategy (net of costs)",
          x: result.results.dates,
          y: result.results.equity,
          line: { color: CHART_COLORS.accent, width: 1.5 },
          hovertemplate: "%{x}<br>%{y:.3f}<extra>strategy</extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: result.results.benchmark_label,
          x: result.results.dates,
          y: result.results.benchmark_equity,
          line: { color: CHART_COLORS.muted, width: 1, dash: "dot" },
          hovertemplate: "%{x}<br>%{y:.3f}<extra>benchmark</extra>",
        },
      ]
    : [];

  const selected = workflow.nodes.find((node) => node.id === selectedNode) ?? null;
  const selectedSpec = selected ? typeById.get(selected.type) : undefined;

  return (
    <div>
      <PageHeader
        eyebrow="Module · Strategy builder"
        title="Visual Strategy Builder"
        description="A constrained node graph that compiles to real backend calculations. Connections are type-checked, cycles are rejected, and the signal is always lagged one bar. There is no option to disable the lag, and no user code is ever executed."
        actions={
          <>
            <Badge variant="outline">{validation?.node_count ?? workflow.nodes.length} nodes</Badge>
            <Badge variant={validation?.valid ? "positive" : "negative"}>{validation?.valid ? "valid DAG" : "invalid"}</Badge>
          </>
        }
      />

      <div className="mb-3 flex flex-wrap items-center gap-2 rounded-md border border-line bg-surface px-3 py-2">
        <Input
          aria-label="Workflow name"
          value={workflow.name}
          onChange={(event) => setWorkflow({ ...workflow, name: event.target.value })}
          className="h-7 w-[220px] text-[11px]"
        />
        <Button size="sm" variant="outline" onClick={undo} disabled={!history.length} aria-label="Undo">
          <Undo2 /> Undo
        </Button>
        <Button size="sm" variant="outline" onClick={redo} disabled={!future.length} aria-label="Redo">
          <Redo2 /> Redo
        </Button>
        <Button size="sm" variant="outline" onClick={saveLocal}>
          <Save /> {saved ? "Saved" : "Save"}
        </Button>
        <Button size="sm" variant="outline" onClick={loadLocal}>
          <FolderOpen /> Load
        </Button>
        <Button size="sm" variant="outline" onClick={() => downloadJson("quantlab-workflow.json", workflow)}>
          <Download /> Export
        </Button>
        <Button size="sm" variant="outline" onClick={() => setImportOpen((current) => !current)}>
          <Upload /> Import
        </Button>
        <Select
          aria-label="Load an example workflow"
          className="ml-auto w-[230px]"
          value=""
          onChange={(event) => loadExample(event.target.value)}
          options={[
            { value: "", label: "Load an example…" },
            ...(examples.data?.examples ?? []).map((row) => ({ value: row.id, label: `${row.name} · ${row.level}` })),
          ]}
        />
        <Button
          size="sm"
          onClick={() => void execute.run(workflow as unknown as Record<string, unknown>)}
          disabled={execute.loading || validation?.valid === false}
        >
          <Play /> {execute.loading ? "Executing…" : "Run workflow"}
        </Button>
      </div>

      {importOpen ? (
        <Card className="mb-3">
          <CardHeader>
            <div>
              <CardTitle>Import workflow JSON</CardTitle>
              <CardDescription>Only the fixed node types are accepted; the server validates every field.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-2">
            <textarea
              value={importText}
              onChange={(event) => setImportText(event.target.value)}
              rows={8}
              spellCheck={false}
              aria-label="Workflow JSON"
              className="w-full resize-y border border-line bg-input p-2 font-mono text-[10px] text-ink focus:outline-none"
              placeholder='{"name": "...", "nodes": [...], "edges": [...]}'
            />
            {importError ? <p className="text-[10px] text-negative">{importError}</p> : null}
            <div className="flex gap-2">
              <Button size="sm" onClick={applyImport}>
                Apply JSON
              </Button>
              <Button size="sm" variant="outline" onClick={() => setImportOpen(false)}>
                Cancel
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : null}

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[1fr_330px]">
        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Graph</CardTitle>
                <CardDescription>Click a node to edit it. Connections are drawn left to right; a cycle is a validation error.</CardDescription>
              </div>
              <Badge variant="outline">hash {validation?.hash.slice(0, 10) ?? "—"}</Badge>
            </CardHeader>
            <CardContent className="pt-2">
              <svg viewBox="0 0 900 220" className="h-[240px] w-full" role="img" aria-label={`Workflow graph with ${workflow.nodes.length} nodes and ${workflow.edges.length} connections`}>
                <defs>
                  <marker id="wf-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                    <path d="M 0 0 L 10 5 L 0 10 z" fill="#64748b" />
                  </marker>
                </defs>
                {workflow.edges.map((edge, index) => {
                  const source = workflow.nodes.find((node) => node.id === edge.source);
                  const target = workflow.nodes.find((node) => node.id === edge.target);
                  if (!source || !target) return null;
                  const x1 = (source.x ?? 0) + NODE_WIDTH;
                  const y1 = (source.y ?? 0) + NODE_HEIGHT / 2;
                  const x2 = target.x ?? 0;
                  const y2 = (target.y ?? 0) + NODE_HEIGHT / 2;
                  return (
                    <path
                      key={`${edge.source}-${edge.source_port}-${edge.target}-${edge.target_port}-${index}`}
                      d={`M ${x1} ${y1} C ${x1 + 60} ${y1}, ${x2 - 60} ${y2}, ${x2} ${y2}`}
                      fill="none"
                      stroke="#3b5570"
                      strokeWidth={1.2}
                      markerEnd="url(#wf-arrow)"
                    />
                  );
                })}
                {workflow.nodes.map((node) => {
                  const spec = typeById.get(node.type);
                  const active = selectedNode === node.id;
                  return (
                    <g
                      key={node.id}
                      transform={`translate(${node.x ?? 0}, ${node.y ?? 0})`}
                      onClick={() => setSelectedNode(node.id)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") setSelectedNode(node.id);
                      }}
                      tabIndex={0}
                      role="button"
                      aria-label={`Select node ${node.id} (${spec?.label ?? node.type})`}
                      className="cursor-pointer outline-none"
                    >
                      <rect
                        width={NODE_WIDTH}
                        height={NODE_HEIGHT}
                        rx={3}
                        fill={active ? "rgba(61,214,232,0.10)" : "#0d1624"}
                        stroke={active ? "#3dd6e8" : "#2a3d57"}
                        strokeWidth={active ? 1.4 : 0.9}
                      />
                      <text x={10} y={20} fontSize={9} fill="#3dd6e8" fontFamily="monospace">
                        {node.id}
                      </text>
                      <text x={10} y={37} fontSize={11} fill="#e7eef7">
                        {spec?.label ?? node.type}
                      </text>
                      <text x={10} y={50} fontSize={8} fill="#64748b">
                        {Object.entries(node.params)
                          .map(([key, value]) => `${key}=${String(value ?? "—")}`)
                          .join(" · ")}
                      </text>
                    </g>
                  );
                })}
              </svg>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>Node library</CardTitle>
                <CardDescription>Only validated node types are available. Parameters are bound server-side.</CardDescription>
              </div>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="flex flex-wrap items-end gap-2">
                <Field label="Node type" htmlFor="wf-new-type" className="w-[240px]">
                  <Select
                    id="wf-new-type"
                    value={newType}
                    onChange={(event) => setNewType(event.target.value)}
                    options={nodeTypes.map((spec) => ({ value: spec.type, label: `${spec.label} · ${spec.category}` }))}
                  />
                </Field>
                <Button size="sm" onClick={addNode} disabled={workflow.nodes.length >= (catalogue.data?.limits.max_nodes ?? 20)}>
                  <Plus /> Add node
                </Button>
                <span className="text-[10px] text-faint">
                  {workflow.nodes.length}/{catalogue.data?.limits.max_nodes ?? 20} nodes · {workflow.edges.length}/{catalogue.data?.limits.max_edges ?? 40} connections
                </span>
              </div>

              <div className="border-t border-line pt-3">
                <div className="label-caps mb-2">Connect ports</div>
                <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                  <Field label="Source node" htmlFor="wf-src">
                    <Select
                      id="wf-src"
                      value={sourceId}
                      onChange={(event) => {
                        setSourceId(event.target.value);
                        const spec = typeById.get(workflow.nodes.find((node) => node.id === event.target.value)?.type ?? "");
                        setSourcePort(Object.keys(spec?.outputs ?? {})[0] ?? "");
                      }}
                      options={workflow.nodes.map((node) => ({ value: node.id, label: node.id }))}
                    />
                  </Field>
                  <Field label="Output port" htmlFor="wf-src-port">
                    <Select
                      id="wf-src-port"
                      value={sourcePort}
                      onChange={(event) => setSourcePort(event.target.value)}
                      options={Object.keys(sourceSpec?.outputs ?? {}).map((port) => ({ value: port, label: `${port} · ${sourceSpec?.outputs[port]}` }))}
                    />
                  </Field>
                  <Field label="Target node" htmlFor="wf-tgt">
                    <Select
                      id="wf-tgt"
                      value={targetId}
                      onChange={(event) => {
                        setTargetId(event.target.value);
                        const spec = typeById.get(workflow.nodes.find((node) => node.id === event.target.value)?.type ?? "");
                        setTargetPort(Object.keys(spec?.inputs ?? {})[0] ?? "");
                      }}
                      options={workflow.nodes.map((node) => ({ value: node.id, label: node.id }))}
                    />
                  </Field>
                  <Field label="Input port" htmlFor="wf-tgt-port">
                    <Select
                      id="wf-tgt-port"
                      value={targetPort}
                      onChange={(event) => setTargetPort(event.target.value)}
                      options={Object.keys(targetSpec?.inputs ?? {}).map((port) => ({ value: port, label: `${port} · ${targetSpec?.inputs[port]}` }))}
                    />
                  </Field>
                </div>
                <Button className="mt-2" size="sm" variant="secondary" onClick={addEdge}>
                  <Plus /> Add connection
                </Button>
              </div>

              {workflow.edges.length ? (
                <div className="flex flex-wrap gap-1.5 border-t border-line pt-3">
                  {workflow.edges.map((edge, index) => (
                    <span key={`${edge.source}-${edge.target}-${index}`} className="inline-flex items-center gap-1 border border-line bg-panel px-1.5 py-1 font-mono text-[9px] text-muted">
                      {edge.source}.{edge.source_port} → {edge.target}.{edge.target_port}
                      <button
                        type="button"
                        aria-label={`Remove connection from ${edge.source} to ${edge.target}`}
                        className="focus-ring text-faint hover:text-negative"
                        onClick={() => commit({ ...workflow, edges: workflow.edges.filter((_, i) => i !== index) })}
                      >
                        ×
                      </button>
                    </span>
                  ))}
                </div>
              ) : null}
            </CardContent>
          </Card>

          {validation ? (
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Validation</CardTitle>
                  <CardDescription>Server-side check of ports, types, parameters, and acyclicity. Execution fails closed on any error.</CardDescription>
                </div>
                <Badge variant={validation.valid ? "positive" : "negative"}>{validation.valid ? "valid" : `${validation.errors.length} errors`}</Badge>
              </CardHeader>
              <CardContent className="space-y-2 text-[11px]">
                {validation.errors.map((error, index) => (
                  <div key={`${error.node}-${error.port}-${index}`} className="flex items-start gap-2 border border-negative/30 bg-negative/5 px-2 py-1.5">
                    <span className="font-mono text-[10px] text-negative">{error.node ?? "workflow"}{error.port ? `.${error.port}` : ""}</span>
                    <span className="text-muted">{error.message}</span>
                  </div>
                ))}
                {validation.warnings.map((warning) => (
                  <p key={warning} className="text-[10px] text-faint">
                    {warning}
                  </p>
                ))}
                {validation.valid && !validation.warnings.length ? (
                  <p className="text-positive">The graph is a valid, fully connected DAG.</p>
                ) : null}
              </CardContent>
            </Card>
          ) : null}

          {execute.error ? <ErrorBlock message={execute.error} onRetry={() => void execute.run(workflow as unknown as Record<string, unknown>)} /> : null}
          {execute.loading && !result ? <LoadingBlock label="Executing the workflow through the backend…" /> : null}

          {result ? (
            <>
              <MetricStrip>
                <Metric label="Sharpe ratio" value={ratio(result.results.headline.sharpe_ratio, 2)} sub="net of costs" />
                <Metric label="Annualized return" value={pct(result.results.headline.annualized_return)} sub={`${result.results.headline.observations} observations`} />
                <Metric label="Annualized volatility" value={pct(result.results.headline.annualized_volatility)} sub="√252 scaling" />
                <Metric label="Max drawdown" value={pct(result.results.headline.max_drawdown, 1)} tone="negative" sub="net of costs" />
                <Metric label="Exposure" value={pct(result.results.exposure, 0)} sub="share of bars long" />
                <Metric label="Cost drag" value={pct(Math.abs(result.results.cost_drag_annualized), 2)} sub={`turnover ${num(result.results.turnover_total, 1)}`} />
              </MetricStrip>

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Equity curve</CardTitle>
                    <CardDescription>
                      Executed by the backend from the validated graph. Signal at t earns the return from t to t+1.
                    </CardDescription>
                  </div>
                  <Badge variant="outline">{(result.validation.hash ?? "").slice(0, 10)}</Badge>
                </CardHeader>
                <CardContent className="pt-2">
                  <Plot
                    data={traces}
                    height={300}
                    ariaLabel="Strategy and buy-and-hold equity curves for the executed workflow"
                    layout={{
                      yaxis: { title: { text: "Growth of 1", font: { size: 10 } } },
                      xaxis: { type: "date", tickformat: "%Y" },
                      margin: { l: 52, r: 12, t: 8, b: 30 },
                    }}
                  />
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <div>
                    <CardTitle>Execution log</CardTitle>
                    <CardDescription>Each node reports what it computed, in topological order.</CardDescription>
                  </div>
                </CardHeader>
                <CardContent className="p-0">
                  <TableWrap>
                    <Table>
                      <THead>
                        <tr>
                          <TH>Node</TH>
                          <TH>Type</TH>
                          <TH>Detail</TH>
                          <THRight>Observations</THRight>
                          <THRight>Value</THRight>
                        </tr>
                      </THead>
                      <TBody>
                        {result.execution_log.map((row) => (
                          <TR key={`${row.node}-${row.detail}`}>
                            <TD className="text-ink">{row.node}</TD>
                            <TD className="text-faint">{row.type}</TD>
                            <TD>{row.detail}</TD>
                            <TDRight>{row.observations ?? "—"}</TDRight>
                            <TDRight>
                              {row.signal_share !== undefined
                                ? pct(row.signal_share, 0)
                                : row.sharpe_ratio !== undefined
                                  ? ratio(row.sharpe_ratio, 2)
                                  : "—"}
                            </TDRight>
                          </TR>
                        ))}
                      </TBody>
                    </Table>
                  </TableWrap>
                </CardContent>
              </Card>
            </>
          ) : null}
        </div>

        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader>
              <div>
                <CardTitle>Node parameters</CardTitle>
                <CardDescription>{selected ? selectedSpec?.description : "Select a node to edit its parameters."}</CardDescription>
              </div>
              {selected ? <Badge variant="accent">{selected.id}</Badge> : null}
            </CardHeader>
            <CardContent className="space-y-3">
              {selected && selectedSpec ? (
                <>
                  {Object.entries(selectedSpec.params).map(([key, rule]) => {
                    const value = selected.params[key];
                    const id = `${selected.id}-${key}`;
                    return (
                      <Field key={key} label={key.replace(/_/g, " ")} htmlFor={id}>
                        {rule.type === "enum" ? (
                          <Select
                            id={id}
                            value={String(value ?? rule.default ?? "")}
                            onChange={(event) => updateParams(selected.id, key, event.target.value)}
                            options={(rule.options ?? []).map((option) => ({ value: option, label: option }))}
                          />
                        ) : rule.type === "date" ? (
                          <Input
                            id={id}
                            type="date"
                            value={typeof value === "string" ? value.slice(0, 10) : ""}
                            onChange={(event) => updateParams(selected.id, key, event.target.value || null)}
                          />
                        ) : rule.type === "string" ? (
                          <Input
                            id={id}
                            value={String(value ?? "")}
                            onChange={(event) => updateParams(selected.id, key, event.target.value)}
                          />
                        ) : (
                          <Input
                            id={id}
                            type="number"
                            min={rule.min}
                            max={rule.max}
                            step={rule.type === "float" ? 0.5 : 1}
                            value={Number(value ?? rule.default ?? 0)}
                            onChange={(event) => updateParams(selected.id, key, Number(event.target.value))}
                          />
                        )}
                      </Field>
                    );
                  })}
                  <div className="flex justify-between gap-2 border-t border-line pt-2">
                    <p className="text-[10px] leading-relaxed text-faint">
                      Inputs: {Object.keys(selectedSpec.inputs).join(", ") || "none"}
                      <br />
                      Outputs: {Object.keys(selectedSpec.outputs).join(", ")}
                    </p>
                    <Button size="sm" variant="danger" onClick={() => removeNode(selected.id)} aria-label={`Delete node ${selected.id}`}>
                      <Trash2 /> Delete
                    </Button>
                  </div>
                </>
              ) : (
                <p className="text-[11px] text-faint">Nothing selected.</p>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Reproducibility</CardTitle>
              <WorkflowIcon className="size-4 text-accent" aria-hidden />
            </CardHeader>
            <CardContent className="space-y-2 text-[10px] leading-relaxed text-faint">
              <p>
                The workflow hash is computed over the canonical graph (nodes sorted by id, edges sorted by endpoints), so reordering the JSON does not
                change it. Export the JSON to reproduce the run exactly.
              </p>
              <p className="font-mono break-all text-muted">{validation?.hash ?? "hash available after validation"}</p>
              {result ? (
                <p>
                  Data: <span className="text-muted">{result.data_notice.label}</span> · synthetic{" "}
                  {result.data_notice.is_synthetic ? "yes" : "no"}
                </p>
              ) : null}
            </CardContent>
          </Card>

          {result ? (
            <Card>
              <CardHeader>
                <CardTitle>Assumptions</CardTitle>
                <Badge variant="warning">research only</Badge>
              </CardHeader>
              <CardContent>
                <NoteList notes={result.assumptions} />
              </CardContent>
            </Card>
          ) : null}

          {catalogue.data ? (
            <Card>
              <CardHeader>
                <CardTitle>Builder rules</CardTitle>
              </CardHeader>
              <CardContent>
                <NoteList notes={catalogue.data.rules} title="Enforced by the backend" />
              </CardContent>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
