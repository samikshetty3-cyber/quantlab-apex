"use client";

import { ArrowRight, Database, Info, Upload } from "lucide-react";
import type { Data } from "plotly.js";
import { useMemo, useRef, useState } from "react";

import { AssetSelect } from "@/components/asset-select";
import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { pct, ratio, num, signedPct, toneFor } from "@/lib/format";
import type { AssetList, CompareResponse, DatasetMeta, MarketPrices } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const DEFAULT_TICKER = "QLX-ALPHA";
const DEFAULT_START = "2015-01-01";
const DEFAULT_END = "2024-12-31";

function rebase(values: number[]): number[] {
  if (!values.length || values[0] === 0) return values;
  const base = values[0];
  return values.map((value) => (value / base) * 100);
}

function dailyReturns(values: number[]): number[] {
  return values.slice(1).map((value, index) => value / values[index] - 1);
}

export default function MarketDashboardPage() {
  const [ticker, setTicker] = useState(DEFAULT_TICKER);
  const [start, setStart] = useState(DEFAULT_START);
  const [end, setEnd] = useState(DEFAULT_END);
  const [uploadMessage, setUploadMessage] = useState<string | null>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const pricesPath = `/v1/market/prices?ticker=${encodeURIComponent(ticker)}&start=${start}&end=${end}`;
  const pricesQuery = useApi<MarketPrices>(pricesPath);

  const compareTickers = useMemo(
    () =>
      (assetsQuery.data?.assets ?? [])
        .filter((asset) => asset.sector !== "Index")
        .slice(0, 10)
        .map((asset) => asset.ticker)
        .join(","),
    [assetsQuery.data],
  );
  const compareQuery = useApi<CompareResponse>(
    compareTickers ? `/v1/market/compare?tickers=${encodeURIComponent(compareTickers)}&start=${start}&end=${end}` : null,
  );

  const upload = useMutation<FormData, { dataset: DatasetMeta; message: string }>("/v1/datasets/upload");

  const assets: DatasetMeta[] = assetsQuery.data?.assets ?? [];
  const prices = pricesQuery.data;
  const summary = prices?.summary;

  const priceTraces: Data[] = prices
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: prices.ticker,
          x: prices.prices.dates,
          y: rebase(prices.prices.close),
          line: { color: CHART_COLORS.accent, width: 1.6 },
          hovertemplate: "%{x}<br>%{y:.2f}<extra>" + prices.ticker + "</extra>",
        },
        ...(prices.benchmark.dates.length
          ? [
              {
                type: "scatter" as const,
                mode: "lines" as const,
                name: `${prices.benchmark.ticker} (benchmark)`,
                x: prices.benchmark.dates,
                y: rebase(prices.benchmark.close),
                line: { color: CHART_COLORS.muted, width: 1.2, dash: "dot" as const },
                hovertemplate: "%{x}<br>%{y:.2f}<extra>benchmark</extra>",
              },
            ]
          : []),
      ]
    : [];

  const returnTraces: Data[] = prices
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: prices.ticker,
          x: prices.prices.dates.slice(1),
          y: dailyReturns(prices.prices.close),
          line: { color: CHART_COLORS.accent, width: 1 },
          hovertemplate: "%{x}<br>%{y:.2%}<extra>" + prices.ticker + "</extra>",
        },
        ...(prices.benchmark.dates.length
          ? [
              {
                type: "scatter" as const,
                mode: "lines" as const,
                name: "Benchmark",
                x: prices.benchmark.dates.slice(1),
                y: dailyReturns(prices.benchmark.close),
                line: { color: CHART_COLORS.faint, width: 0.8 },
                hovertemplate: "%{x}<br>%{y:.2%}<extra>benchmark</extra>",
              },
            ]
          : []),
      ]
    : [];

  const onUpload = async (file: File) => {
    setUploadMessage(null);
    const form = new FormData();
    form.append("file", file);
    const result = await upload.run(form);
    if (result) {
      setTicker(result.dataset.ticker);
      setUploadMessage(`Loaded ${result.dataset.ticker} · ${result.dataset.observations.toLocaleString()} rows accepted.`);
      assetsQuery.reload();
      if (fileRef.current) fileRef.current.value = "";
    }
  };

  const selectedMeta = prices?.dataset ?? assets.find((asset) => asset.ticker === ticker);
  const dataNotice = prices?.data_notice ?? assetsQuery.data?.data_notice;

  return (
    <div>
      <PageHeader
        eyebrow="Module 01 · Market data"
        title="Market Overview"
        description="Inspect historical closes, returns, drawdowns, and benchmark-relative performance. Adjust the window, search the universe, or upload a single-series CSV. The bundled universe is a deterministic synthetic dataset, not real market history."
        actions={
          <>
            <Button variant="secondary" size="sm" onClick={() => fileRef.current?.click()} disabled={upload.loading}>
              <Upload /> {upload.loading ? "Validating…" : "Upload CSV"}
            </Button>
            <input
              ref={fileRef}
              type="file"
              accept=".csv,text/csv"
              aria-label="Upload a price CSV"
              tabIndex={-1}
              className="sr-only"
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) void onUpload(file);
              }}
            />
            <Badge variant="warning">synthetic demo</Badge>
          </>
        }
      />

      <div className="mb-4 flex flex-col gap-2 rounded-md border border-line bg-surface px-3 py-2.5 sm:flex-row sm:items-end">
        <Field label="Asset" htmlFor="dashboard-asset" className="sm:w-[280px]">
          <AssetSelect id="dashboard-asset" assets={assets} value={ticker} onChange={setTicker} />
        </Field>
        <Field label="Start" htmlFor="dashboard-start" className="sm:w-[150px]">
          <input
            id="dashboard-start"
            type="date"
            value={start}
            max={end}
            onChange={(event) => setStart(event.target.value)}
            className="focus-ring h-8 w-full rounded-sm border border-line bg-input px-2 text-xs text-ink"
          />
        </Field>
        <Field label="End" htmlFor="dashboard-end" className="sm:w-[150px]">
          <input
            id="dashboard-end"
            type="date"
            value={end}
            min={start}
            onChange={(event) => setEnd(event.target.value)}
            className="focus-ring h-8 w-full rounded-sm border border-line bg-input px-2 text-xs text-ink"
          />
        </Field>
        <div className="flex items-center gap-2 pb-0.5 sm:ml-auto">
          <Button
            variant="ghost"
            size="sm"
            onClick={() => {
              setTicker(DEFAULT_TICKER);
              setStart(DEFAULT_START);
              setEnd(DEFAULT_END);
            }}
          >
            Reset
          </Button>
          <Button variant="secondary" size="sm" onClick={() => pricesQuery.reload()}>
            Refresh data
          </Button>
        </div>
      </div>

      {upload.error ? <div className="mb-3"><ErrorBlock message={upload.error} /></div> : null}
      {uploadMessage ? (
        <div className="mb-3 flex items-center gap-2 rounded-sm border border-positive/40 bg-positive/10 px-3 py-2 text-[11px] text-positive">
          <Database className="size-3.5" aria-hidden />
          {uploadMessage}
        </div>
      ) : null}
      {prices?.limitations?.length ? (
        <div className="mb-3 rounded-sm border border-warning/40 bg-warning/10 px-3 py-2 text-[10px] leading-relaxed text-warning">
          {prices.limitations.join(" ")}
        </div>
      ) : null}

      {pricesQuery.loading && !prices ? (
        <LoadingBlock label="Loading price history and summary statistics…" />
      ) : pricesQuery.error ? (
        <ErrorBlock message={pricesQuery.error} onRetry={pricesQuery.reload} />
      ) : prices && summary ? (
        <>
          <MetricStrip>
            <Metric
              label="Last close"
              value={num(prices.prices.close.at(-1), 2)}
              sub={`${prices.range.end} · ${prices.ticker}`}
            />
            <Metric
              label="Total return"
              value={signedPct(summary.total_return)}
              sub={`${prices.range.observations.toLocaleString()} sessions`}
              tone={toneFor(summary.total_return)}
            />
            <Metric
              label="Annualized return"
              value={signedPct(summary.annualized_return)}
              sub="geometric, 252/yr"
              tone={toneFor(summary.annualized_return)}
            />
            <Metric label="Annualized volatility" value={pct(summary.annualized_volatility)} sub="daily σ × √252" />
            <Metric
              label="Max drawdown"
              value={pct(summary.max_drawdown)}
              sub={summary.max_drawdown_peak ? `peak ${summary.max_drawdown_peak}` : undefined}
              tone="negative"
            />
            <Metric label="Beta vs benchmark" value={ratio(summary.beta)} sub={prices.benchmark.ticker} />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Close price, rebased</CardTitle>
                  <CardDescription>Both series indexed to 100 at the first observation in the selected window.</CardDescription>
                </div>
                <Badge variant="outline">{prices.ticker}</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={priceTraces}
                  height={320}
                  ariaLabel={`Rebased closing price of ${prices.ticker} against ${prices.benchmark.ticker}`}
                  layout={{
                    yaxis: { title: { text: "Index (start = 100)", font: { size: 10 } } },
                    xaxis: { type: "date", tickformat: "%Y" },
                    margin: { l: 48, r: 12, t: 8, b: 30 },
                  }}
                />
              </CardContent>
              {dataNotice ? <DataProvenance notice={dataNotice} dataset={selectedMeta} /> : null}
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Calendar-year returns</CardTitle>
                  <CardDescription>Compounded within each calendar year, asset versus benchmark.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap className="max-h-[344px] overflow-y-auto">
                  <Table>
                    <THead className="sticky top-0 bg-surface">
                      <tr>
                        <TH>Year</TH>
                        <THRight>{prices.ticker.replace("QLX-", "")}</THRight>
                        <THRight>Bench</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {prices.yearly.map((row) => (
                        <TR key={row.year}>
                          <TD className="text-ink">{row.year}</TD>
                          <TDRight className={row.strategy_return >= 0 ? "text-positive" : "text-negative"}>
                            {signedPct(row.strategy_return)}
                          </TDRight>
                          <TDRight className={row.benchmark_return >= 0 ? "text-positive" : "text-negative"}>
                            {signedPct(row.benchmark_return)}
                          </TDRight>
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
                <CardTitle>Daily returns</CardTitle>
                <CardDescription>Simple close-to-close returns. Hover for exact session values.</CardDescription>
              </div>
              <div className="flex items-center gap-2 text-[10px] text-faint">
                <Info className="size-3" aria-hidden />
                Extreme days drive cumulative outcomes.
              </div>
            </CardHeader>
            <CardContent className="pt-2">
              <Plot
                data={returnTraces}
                height={220}
                ariaLabel={`Daily returns of ${prices.ticker} and its benchmark`}
                layout={{
                  yaxis: { tickformat: ".1%", zeroline: true, zerolinecolor: "#2a3d57" },
                  xaxis: { type: "date", tickformat: "%Y" },
                  margin: { l: 52, r: 12, t: 8, b: 30 },
                }}
              />
            </CardContent>
          </Card>

          <Card className="mt-4">
            <CardHeader>
              <div>
                <CardTitle>Cross-sectional comparison</CardTitle>
                <CardDescription>
                  Same window for every series. Click a row to load it above. Statistics are in-sample and do not
                  predict future performance.
                </CardDescription>
              </div>
              <Badge variant="outline">{compareQuery.data?.rows.length ?? 0} series</Badge>
            </CardHeader>
            <CardContent className="p-0">
              {compareQuery.error ? (
                <div className="p-4">
                  <ErrorBlock message={compareQuery.error} onRetry={compareQuery.reload} />
                </div>
              ) : (
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Ticker</TH>
                        <TH>Name</TH>
                        <THRight>Total return</THRight>
                        <THRight>Ann. return</THRight>
                        <THRight>Ann. vol</THRight>
                        <THRight>Sharpe</THRight>
                        <THRight>Sortino</THRight>
                        <THRight>Max DD</THRight>
                        <THRight>Beta</THRight>
                        <TH />
                      </tr>
                    </THead>
                    <TBody>
                      {(compareQuery.data?.rows ?? []).map((row) => (
                        <TR key={row.ticker} className={row.ticker === ticker ? "bg-accent-soft" : undefined}>
                          <TD className="font-mono text-[10px] text-ink">{row.ticker}</TD>
                          <TD className="max-w-[220px] truncate">{row.dataset.name}</TD>
                          <TDRight className={row.total_return >= 0 ? "text-positive" : "text-negative"}>
                            {signedPct(row.total_return)}
                          </TDRight>
                          <TDRight>{signedPct(row.annualized_return)}</TDRight>
                          <TDRight>{pct(row.annualized_volatility)}</TDRight>
                          <TDRight>{ratio(row.sharpe_ratio)}</TDRight>
                          <TDRight>{ratio(row.sortino_ratio)}</TDRight>
                          <TDRight className="text-negative">{pct(row.max_drawdown)}</TDRight>
                          <TDRight>{ratio(row.beta)}</TDRight>
                          <TD>
                            <Button variant="ghost" size="sm" onClick={() => setTicker(row.ticker)} aria-label={`Load ${row.ticker}`}>
                              <ArrowRight />
                            </Button>
                          </TD>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              )}
            </CardContent>
            {compareQuery.data ? (
              <CardContent className="border-t border-line py-2.5 text-[10px] text-faint">
                {compareQuery.data.limitations.join(" ")}
              </CardContent>
            ) : null}
          </Card>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Dataset provenance</CardTitle>
                <Badge variant="warning">not real market data</Badge>
              </CardHeader>
              <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
                <div className="grid grid-cols-[110px_1fr] gap-y-1.5">
                  <span className="text-faint">Ticker</span>
                  <span className="font-mono text-ink">{selectedMeta?.ticker}</span>
                  <span className="text-faint">Name</span>
                  <span>{selectedMeta?.name}</span>
                  <span className="text-faint">Sector</span>
                  <span>{selectedMeta?.sector}</span>
                  <span className="text-faint">Source</span>
                  <span>{selectedMeta?.source}</span>
                  <span className="text-faint">Coverage</span>
                  <span className="tnum">
                    {selectedMeta?.start} → {selectedMeta?.end} · {selectedMeta?.observations.toLocaleString()} obs
                  </span>
                  <span className="text-faint">Frequency</span>
                  <span>Daily, close-to-close</span>
                </div>
                <p className="border-t border-line pt-2 text-[10px] text-faint">{dataNotice?.disclaimer}</p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Bring your own series</CardTitle>
                <CardDescription>CSV with required `date` and `close` columns. Optional OHLCV columns are accepted.</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex items-center gap-2">
                  <Button variant="secondary" size="sm" onClick={() => fileRef.current?.click()} disabled={upload.loading}>
                    <Upload /> Choose CSV
                  </Button>
                  <span className="text-[10px] text-faint">≤ 5 MB · ≥ 60 valid rows · one series</span>
                </div>
                <p className="text-[10px] leading-relaxed text-faint">
                  Uploads are validated server-side, stored with a generated identifier, and become available in every
                  module. Multi-ticker files, non-positive prices, and malformed dates are rejected with an explicit error.
                  Benchmarks use the bundled synthetic index unless a study specifies otherwise.
                </p>
                {upload.error ? <ErrorBlock message={upload.error} /> : null}
              </CardContent>
            </Card>
          </div>
        </>
      ) : (
        <div className="rounded-md border border-dashed border-line px-4 py-12 text-center text-xs text-faint">
          Select an asset to begin.
        </div>
      )}
    </div>
  );
}
