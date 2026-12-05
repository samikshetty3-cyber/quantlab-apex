"use client";

import { Landmark, RefreshCw } from "lucide-react";
import type { Data } from "plotly.js";
import { useMemo, useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio, signedPct } from "@/lib/format";
import type { MacroDashboard } from "@/lib/types";
import { useApi } from "@/lib/use-api";

type Transform = "level" | "change" | "yoy";

interface SeriesDetail {
  series_id: string;
  transform: Transform;
  transform_note: string;
  dates: string[];
  values: number[];
  summary: MacroDashboard["series"][number]["summary"];
  caveats: string[];
  retrieved_at: string;
  spec: { title: string; units: string; frequency: string; seasonal_adjustment: string; provider: string };
}

export default function MacroPage() {
  const dashboard = useApi<MacroDashboard>("/v1/macro/dashboard");
  const [selectedSeries, setSelectedSeries] = useState("CPIAUCSL");
  const [transform, setTransform] = useState<Transform>("yoy");
  const detail = useApi<SeriesDetail>(`/v1/macro/series/${selectedSeries}?transform=${transform}`);

  const data = dashboard.data;
  const recessions = data?.recessions ?? [];
  const recessionShapes = recessions.flatMap((recession) => {
    const end = recession.end ?? data?.dataset.end ?? recession.start;
    return [
      { type: "rect" as const, xref: "x" as const, yref: "paper" as const, x0: recession.start, x1: end, y0: 0, y1: 1, fillcolor: "rgba(176,125,26,0.10)", line: { width: 0 }, layer: "below" as const },
    ];
  });

  const detailTrace: Data[] = detail.data
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: `${detail.data.series_id} (${transform})`,
          x: detail.data.dates,
          y: detail.data.values,
          line: { color: CHART_COLORS.accent, width: 1.5 },
          hovertemplate: `%{x}<br>%{y:.3f} ${detail.data.spec.units}<extra></extra>`,
        },
      ]
    : [];

  const curveTraces: Data[] = data
    ? [
        { type: "scatter", mode: "lines", name: "2-year", x: data.yield_curve.dates, y: data.yield_curve.two_year, line: { color: CHART_COLORS.accent, width: 1.3 }, hovertemplate: "%{x}<br>2Y %{y:.2f}%<extra></extra>" },
        { type: "scatter", mode: "lines", name: "10-year", x: data.yield_curve.dates, y: data.yield_curve.ten_year, line: { color: CHART_COLORS.violet, width: 1.3 }, hovertemplate: "%{x}<br>10Y %{y:.2f}%<extra></extra>" },
      ]
    : [];

  const spreadTraces: Data[] = data
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "10Y − 2Y",
          x: data.yield_curve.dates,
          y: data.yield_curve.spread,
          line: { color: CHART_COLORS.warning, width: 1.2 },
          fill: "tozeroy",
          fillcolor: "rgba(176,125,26,0.10)",
          hovertemplate: "%{x}<br>spread %{y:.2f} pp<extra></extra>",
        },
        { type: "scatter", mode: "lines", name: "Zero", x: data.yield_curve.dates, y: data.yield_curve.dates.map(() => 0), line: { color: CHART_COLORS.faint, width: 0.8, dash: "dot" }, hoverinfo: "skip" },
      ]
    : [];

  const corrTrace: Data[] = useMemo(() => {
    if (!data) return [];
    return [
      {
        type: "heatmap",
        z: data.correlation.matrix,
        x: data.correlation.tickers,
        y: data.correlation.tickers,
        zmin: -1,
        zmax: 1,
        colorscale: [
          [0, "#6b2b34"],
          [0.5, "#132132"],
          [1, "#0f6b63"],
        ],
        text: data.correlation.matrix.map((row) => row.map((value) => (value == null ? "—" : value.toFixed(2)))),
        texttemplate: "%{text}",
        textfont: { size: 9, color: "#dbe7f3" },
        hovertemplate: "%{y} / %{x}<br>ρ = %{z:.3f}<extra></extra>",
        colorbar: { thickness: 7, len: 0.8, tickfont: { size: 8 }, outlinewidth: 0 },
      } as unknown as Data,
    ];
  }, [data]);

  return (
    <div>
      <PageHeader
        eyebrow="Module 10 · Macroeconomic intelligence"
        title="Macro Intelligence"
        description="A locally built snapshot of ten U.S. public macroeconomic series from FRED's public CSV endpoint: CPI, unemployment, payrolls, real GDP, industrial production, the federal funds rate, Treasury yields, the yield-curve spread, and the NBER recession indicator. Fixed snapshot; not a live or vintage feed."
        actions={<>{data ? <Badge variant="outline">retrieved {data.dataset.retrieved_at.slice(0, 10)}</Badge> : null}<Badge variant="warning">revision-prone</Badge><Button variant="outline" size="icon" onClick={() => { dashboard.reload(); detail.reload(); }} aria-label="Reload macro snapshot"><RefreshCw /></Button></>}
      />

      {dashboard.loading && !data ? <LoadingBlock label="Loading the macro snapshot and aligning frequencies…" /> : null}
      {dashboard.error ? <ErrorBlock message={dashboard.error} onRetry={dashboard.reload} /> : null}

      {data ? (
        <>
          <MetricStrip>
            <Metric label="Latest 10Y" value={`${num(data.yield_curve.latest.ten_year, 2)}%`} sub={`on ${data.yield_curve.latest.date}`} />
            <Metric label="Latest 2Y" value={`${num(data.yield_curve.latest.two_year, 2)}%`} sub="constant maturity" />
            <Metric label="10Y−2Y spread" value={`${num(data.yield_curve.latest.spread_10y_2y, 2)} pp`} tone={data.yield_curve.latest.inverted ? "negative" : "positive"} sub={data.yield_curve.latest.inverted ? "inverted" : "positive slope"} />
            <Metric label="Inversion days" value={data.yield_curve.inversion_days.toLocaleString()} sub={pct(data.yield_curve.inversion_share, 1) + " of sample"} />
            <Metric label="Series loaded" value={String(data.series.length)} sub={`${data.dataset.start} → ${data.dataset.end}`} />
            <Metric label="Recessions" value={String(recessions.length)} sub="NBER USREC, hindsight" />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-[1.5fr_1fr]">
            <Card>
              <CardHeader>
                <div><CardTitle>Series explorer</CardTitle><CardDescription>{detail.data?.transform_note ?? "Native level or transformation from the public snapshot."}</CardDescription></div>
                <div className="flex flex-wrap items-center gap-2">
                  <Select value={selectedSeries} onChange={(e) => setSelectedSeries(e.target.value)} aria-label="Macro series" className="w-[160px]" options={data.series.map((series) => ({ value: series.series_id, label: series.series_id }))} />
                  <Select value={transform} onChange={(e) => setTransform(e.target.value as Transform)} aria-label="Transformation" className="w-[112px]" options={[{ value: "level", label: "Level" }, { value: "change", label: "Change" }, { value: "yoy", label: "Year over year" }]} />
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                {detail.error ? <ErrorBlock message={detail.error} onRetry={detail.reload} /> : null}
                {detail.loading && !detail.data ? <LoadingBlock label="Loading series…" /> : null}
                {detail.data ? (
                  <>
                    <div className="mb-2 flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-faint">
                      <span>{detail.data.spec.title}</span>
                      <span>{detail.data.spec.units}</span>
                      <span>{detail.data.spec.frequency}</span>
                      <span>{detail.data.spec.seasonal_adjustment}</span>
                      <span className="text-warning">shaded = NBER recession</span>
                    </div>
                    <Plot data={detailTrace} height={300} ariaLabel={`${selectedSeries} macro series, ${transform}`} layout={{ shapes: recessionShapes, xaxis: { type: "date", tickformat: "%Y" }, yaxis: { title: { text: transform === "yoy" ? "% change" : detail.data.spec.units, font: { size: 10 } } }, margin: { l: 58, r: 12, t: 8, b: 30 } }} />
                    <div className="mt-2 grid grid-cols-2 gap-2 border-t border-line pt-2 text-[10px] sm:grid-cols-4">
                      <div><span className="text-faint">Latest</span><div className="tnum text-ink">{num(detail.data.summary.latest, 3)}</div></div>
                      <div><span className="text-faint">Year ago</span><div className="tnum text-ink">{num(detail.data.summary.year_ago, 3)}</div></div>
                      <div><span className="text-faint">1Y change</span><div className="tnum text-ink">{num(detail.data.summary.change_vs_year_ago, 3)}</div></div>
                      <div><span className="text-faint">1Y percent</span><div className="tnum text-ink">{signedPct(detail.data.summary.percent_change_vs_year_ago)}</div></div>
                    </div>
                  </>
                ) : null}
              </CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Yield curve</CardTitle><CardDescription>Constant-maturity Treasury yields and the published 10Y−2Y spread. Inversion is a signal, not a timing rule.</CardDescription></div><Landmark className="size-4 text-accent" aria-hidden /></CardHeader>
              <CardContent className="pt-2">
                <Plot data={curveTraces} height={205} ariaLabel="Two-year and ten-year Treasury yields" layout={{ shapes: recessionShapes, xaxis: { type: "date", tickformat: "%Y" }, yaxis: { title: { text: "Yield %", font: { size: 10 } } }, margin: { l: 46, r: 12, t: 8, b: 26 } }} />
                <Plot data={spreadTraces} height={150} ariaLabel="Ten-year minus two-year Treasury spread" layout={{ shapes: recessionShapes, xaxis: { type: "date", tickformat: "%Y" }, yaxis: { title: { text: "pp", font: { size: 10 } } }, margin: { l: 46, r: 12, t: 8, b: 26 }, showlegend: false }} />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{data.yield_curve.note}</CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader><div><CardTitle>Latest indicator readings</CardTitle><CardDescription>Native units and latest observation date. Frequencies differ; do not read this as a synchronized panel.</CardDescription></div><Badge variant="outline">{data.series.length} series</Badge></CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Series</TH><TH>Units</TH><TH>Latest date</TH><THRight>Latest</THRight><THRight>1Y %</THRight></tr></THead><TBody>
                  {data.series.map((series) => (
                    <TR key={series.series_id}>
                      <TD className="text-ink"><button type="button" className="text-accent hover:underline" onClick={() => setSelectedSeries(series.series_id)}>{series.series_id}</button><div className="max-w-[210px] truncate text-[9px] text-faint" title={series.summary.title}>{series.summary.title}</div></TD>
                      <TD className="max-w-[140px] whitespace-normal text-[9px]">{series.summary.units}</TD>
                      <TD>{series.summary.latest_date}</TD>
                      <TDRight className="text-ink">{num(series.summary.latest, 3)}</TDRight>
                      <TDRight className={(series.summary.percent_change_vs_year_ago ?? 0) >= 0 ? "text-positive" : "text-negative"}>{signedPct(series.summary.percent_change_vs_year_ago)}</TDRight>
                    </TR>
                  ))}
                </TBody></Table></TableWrap>
              </CardContent>
            </Card>

            <Card>
              <CardHeader><div><CardTitle>Monthly-change correlation</CardTitle><CardDescription>Pearson correlation of month-end period-over-period percentage changes. Mixed frequencies are resampled to month-end; this is descriptive, not causal.</CardDescription></div><Badge variant="outline">{data.correlation.common_observations} months</Badge></CardHeader>
              <CardContent className="pt-2">
                <Plot data={corrTrace} height={340} ariaLabel="Correlation heatmap of macro series changes" layout={{ margin: { l: 72, r: 50, t: 8, b: 62 }, xaxis: { tickangle: -32, tickfont: { size: 8 } }, yaxis: { autorange: "reversed", tickfont: { size: 8 } } }} />
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{data.correlation.method}</CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader><CardTitle>NBER recession periods in the snapshot</CardTitle><Badge variant="outline">{recessions.length}</Badge></CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Start</TH><TH>End</TH><THRight>Months</THRight></tr></THead><TBody>
                  {recessions.map((recession) => (<TR key={recession.start}><TD className="text-ink">{recession.start}</TD><TD>{recession.end ?? <Badge variant="warning">ongoing</Badge>}</TD><TDRight>{recession.months}</TDRight></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">Dates are the USREC monthly indicator, which is revised with hindsight. They are not known in real time at the start of a recession.</CardContent>
            </Card>

            <Card>
              <CardHeader><CardTitle>Provenance & limitations</CardTitle><Badge variant="warning">snapshot</Badge></CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-[100px_1fr] gap-y-1 text-[10px]">
                  <span className="text-faint">Provider</span><span className="text-muted">{data.dataset.provider}</span>
                  <span className="text-faint">License</span><span className="text-muted">{data.dataset.license}</span>
                  <span className="text-faint">Retrieved</span><span className="text-muted">{data.dataset.retrieved_at}</span>
                  <span className="text-faint">Coverage</span><span className="text-muted">{data.dataset.start} → {data.dataset.end}</span>
                  <span className="text-faint">Source</span><a href={data.dataset.source_url} target="_blank" rel="noreferrer" className="truncate text-accent hover:underline">{data.dataset.source_url}</a>
                </div>
                <NoteList notes={data.caveats} title="Caveats" />
                <p className="border-t border-line pt-2 text-[9px] leading-relaxed text-faint">
                  Macro results are fetched by a bundled script from FRED&apos;s public CSV endpoint, not from a live keyed API.
                  Release timing and revisions are ignored. Do not treat this snapshot as point-in-time data for a macro trading backtest.
                </p>
              </CardContent>
            </Card>
          </div>
        </>
      ) : null}
    </div>
  );
}
