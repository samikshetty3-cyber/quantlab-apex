"use client";

import { Download, FileJson, Search, ShieldCheck } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useMemo, useState } from "react";

import { DataProvenance, ErrorBlock, LoadingBlock, Metric, MetricStrip, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { downloadCsv, downloadJson, safeFilename } from "@/lib/download";
import { num, pct, ratio, signedPct } from "@/lib/format";
import type { AssetList, DatasetMeta, DatasetQuality, MarketPrices } from "@/lib/types";
import { useApi } from "@/lib/use-api";

export default function DataExplorerPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [search, setSearch] = useState("");
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const qualityQuery = useApi<DatasetQuality>(`/v1/datasets/${encodeURIComponent(ticker)}/quality`);
  const pricesQuery = useApi<MarketPrices>(`/v1/market/prices?ticker=${encodeURIComponent(ticker)}`);
  const assets = assetsQuery.data?.assets ?? [];

  useEffect(() => {
    const requested = new URLSearchParams(window.location.search).get("ticker");
    if (requested) setTicker(requested.toUpperCase());
  }, []);

  useEffect(() => {
    const url = new URL(window.location.href);
    url.searchParams.set("ticker", ticker);
    window.history.replaceState({}, "", url.toString());
  }, [ticker]);

  const filtered = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return assets;
    return assets.filter(
      (asset) =>
        asset.ticker.toLowerCase().includes(term) ||
        asset.name.toLowerCase().includes(term) ||
        asset.sector.toLowerCase().includes(term) ||
        asset.source.toLowerCase().includes(term),
    );
  }, [assets, search]);

  const quality = qualityQuery.data;
  const prices = pricesQuery.data;
  const selected = assets.find((asset) => asset.ticker === ticker);
  const dataset: DatasetMeta | undefined = quality?.dataset ?? selected;

  const priceTrace: Data[] = prices
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: prices.ticker,
          x: prices.prices.dates,
          y: prices.prices.close,
          line: { color: CHART_COLORS.accent, width: 1.3 },
          hovertemplate: "%{x}<br>%{y:.2f}<extra>close</extra>",
        },
      ]
    : [];

  const exportSeries = () => {
    if (!prices) return;
    downloadCsv(`${safeFilename(prices.ticker)}-series.csv`, ["date", "close", "volume"], prices.prices.dates.map((date, index) => [date, prices.prices.close[index], prices.prices.volume[index]]));
  };

  return (
    <div>
      <PageHeader
        eyebrow="Module 02 · Data infrastructure"
        title="Data Explorer"
        description="Inspect coverage, gaps, missing fields, descriptive statistics, and the exact fingerprint behind every result. Uploaded series are user-provided; bundled series are synthetic and labeled. Macro data lives in its own module."
        actions={
          <>
            <Badge variant="outline">{(assetsQuery.data?.assets.length ?? 0).toLocaleString()} datasets</Badge>
            <Badge variant="warning">provenance first</Badge>
          </>
        }
      />

      <div className="mb-4 grid gap-3 rounded-md border border-line bg-surface p-3 lg:grid-cols-[1fr_280px]">
        <div>
          <div className="mb-2 flex items-center gap-2">
            <Search className="size-3.5 text-faint" aria-hidden />
            <Input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Filter by ticker, name, sector, or source…" aria-label="Filter datasets" />
          </div>
          <div className="max-h-[178px] overflow-y-auto border border-line">
            {filtered.map((asset) => (
              <button
                key={asset.ticker}
                type="button"
                onClick={() => setTicker(asset.ticker)}
                className={`flex w-full items-center gap-2 border-b border-line px-2.5 py-1.5 text-left text-[10px] last:border-b-0 ${
                  asset.ticker === ticker ? "bg-accent-soft text-ink" : "text-muted hover:bg-panel"
                }`}
                aria-pressed={asset.ticker === ticker}
              >
                <span className="w-[100px] shrink-0 font-mono text-[10px] text-accent">{asset.ticker}</span>
                <span className="min-w-0 flex-1 truncate">{asset.name}</span>
                <span className="hidden shrink-0 text-faint sm:inline">{asset.sector}</span>
                {asset.is_synthetic ? <Badge variant="warning">synth</Badge> : <Badge variant="outline">user</Badge>}
              </button>
            ))}
            {!filtered.length ? <div className="px-3 py-4 text-[10px] text-faint">No dataset matches.</div> : null}
          </div>
        </div>

        <div className="border-t border-line pt-3 lg:border-l lg:border-t-0 lg:pl-3 lg:pt-0">
          <div className="label-caps mb-1.5">Selected dataset</div>
          <div className="font-mono text-[12px] text-ink">{ticker}</div>
          <div className="mt-1 text-[10px] leading-relaxed text-muted">{dataset?.name}</div>
          <dl className="mt-3 grid grid-cols-[86px_1fr] gap-y-1 text-[10px]">
            <dt className="text-faint">Source</dt>
            <dd className="truncate text-muted" title={dataset?.source}>{dataset?.source}</dd>
            <dt className="text-faint">Coverage</dt>
            <dd className="tnum text-muted">{dataset?.start} → {dataset?.end}</dd>
            <dt className="text-faint">Rows</dt>
            <dd className="tnum text-muted">{dataset?.observations.toLocaleString()}</dd>
            <dt className="text-faint">Adjustment</dt>
            <dd className="text-muted">{dataset?.adjustment ?? "documented in provenance"}</dd>
            <dt className="text-faint">Fingerprint</dt>
            <dd className="truncate font-mono text-[9px] text-muted" title={dataset?.fingerprint}>{dataset?.fingerprint?.slice(0, 16) ?? "computing"}…</dd>
          </dl>
          <div className="mt-3 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" onClick={exportSeries} disabled={!prices}>
              <Download /> Series CSV
            </Button>
            <Button variant="outline" size="sm" onClick={() => quality && downloadJson(`${safeFilename(ticker)}-quality.json`, quality)} disabled={!quality}>
              <FileJson /> Quality JSON
            </Button>
          </div>
        </div>
      </div>

      {qualityQuery.error ? <div className="mb-4"><ErrorBlock message={qualityQuery.error} onRetry={qualityQuery.reload} /></div> : null}
      {qualityQuery.loading && !quality ? <LoadingBlock label="Building coverage, gap, and quality diagnostics…" /> : null}

      {quality && prices ? (
        <>
          <MetricStrip>
            <Metric label="Observations" value={quality.coverage.observations.toLocaleString()} sub={`${quality.coverage.expected_business_days.toLocaleString()} weekdays`} />
            <Metric label="Annualized volatility" value={pct(quality.descriptive.annualized_volatility)} sub="daily σ × √252" />
            <Metric label="Missing weekdays" value={quality.coverage.missing_business_days.toLocaleString()} sub="incl. exchange holidays" />
            <Metric label="Best / worst day" value={`${signedPct(quality.descriptive.best_day)} / ${signedPct(quality.descriptive.worst_day)}`} sub="simple close-to-close" />
            <Metric label="Skewness" value={ratio(quality.descriptive.skewness)} sub="normal = 0" />
            <Metric label="Excess kurtosis" value={ratio(quality.descriptive.excess_kurtosis)} sub="normal = 0" />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Close history</CardTitle>
                  <CardDescription>{prices.ticker} · unadjusted close as supplied · {prices.range.observations.toLocaleString()} observations</CardDescription>
                </div>
                <Badge variant={quality.dataset.is_synthetic ? "warning" : "outline"}>{quality.dataset.is_synthetic ? "synthetic" : "user upload"}</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={priceTrace}
                  height={300}
                  ariaLabel={`Close price history for ${prices.ticker}`}
                  layout={{ yaxis: { title: { text: "Close", font: { size: 10 } } }, xaxis: { type: "date", tickformat: "%Y" }, margin: { l: 52, r: 12, t: 8, b: 30 } }}
                />
              </CardContent>
              <DataProvenance notice={quality.data_notice} dataset={quality.dataset} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Integrity checks</CardTitle>
                  <CardDescription>Warnings are diagnostics, not data corrections.</CardDescription>
                </div>
                <ShieldCheck className="size-4 text-positive" aria-hidden />
              </CardHeader>
              <CardContent className="space-y-2">
                {quality.warnings.length ? (
                  quality.warnings.map((warning) => (
                    <div key={warning} className="border-l-2 border-warning bg-panel px-2 py-1.5 text-[10px] leading-relaxed text-warning">
                      {warning}
                    </div>
                  ))
                ) : (
                  <div className="border-l-2 border-positive bg-panel px-2 py-1.5 text-[10px] text-positive">No structural warnings in this window.</div>
                )}
                <div className="grid grid-cols-2 gap-px border border-line bg-line text-[10px]">
                  {Object.entries(quality.quality).map(([key, value]) => (
                    <div key={key} className="bg-surface p-2">
                      <div className="text-faint">{key.replaceAll("_", " ")}</div>
                      <div className="tnum mt-0.5 text-ink">{typeof value === "number" ? value.toLocaleString() : String(value)}</div>
                    </div>
                  ))}
                </div>
                <p className="border-t border-line pt-2 text-[9px] leading-relaxed text-faint">{quality.method}</p>
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Descriptive statistics</CardTitle>
                <Badge variant="outline">sample</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <TBody>
                      {[
                        ["First close", num(quality.descriptive.first_close, 3)],
                        ["Last close", num(quality.descriptive.last_close, 3)],
                        ["Minimum close", num(quality.descriptive.min_close, 3)],
                        ["Maximum close", num(quality.descriptive.max_close, 3)],
                        ["Mean daily return", signedPct(quality.descriptive.mean_daily_return, 4)],
                        ["Daily volatility", pct(quality.descriptive.daily_volatility, 4)],
                        ["Annualized volatility", pct(quality.descriptive.annualized_volatility)],
                        ["Skewness", ratio(quality.descriptive.skewness)],
                        ["Excess kurtosis", ratio(quality.descriptive.excess_kurtosis)],
                        ["Best day", signedPct(quality.descriptive.best_day)],
                        ["Worst day", signedPct(quality.descriptive.worst_day)],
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
                <div>
                  <CardTitle>Missing values & coverage</CardTitle>
                  <CardDescription>Raw column nulls after normalization, plus calendar gaps.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Field</TH>
                        <THRight>Missing</THRight>
                        <THRight>Share</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {Object.entries(quality.missing_values).map(([field, count]) => (
                        <TR key={field}>
                          <TD className="text-ink">{field}</TD>
                          <TDRight>{count.toLocaleString()}</TDRight>
                          <TDRight>{pct(count / Math.max(quality.coverage.observations, 1), 1)}</TDRight>
                        </TR>
                      ))}
                      <TR>
                        <TD className="text-ink">weekday gaps</TD>
                        <TDRight>{quality.coverage.missing_business_days.toLocaleString()}</TDRight>
                        <TDRight>{pct(quality.coverage.missing_business_days / Math.max(quality.coverage.expected_business_days, 1), 1)}</TDRight>
                      </TR>
                      <TR>
                        <TD className="text-ink">duplicate source dates</TD>
                        <TDRight>{quality.coverage.duplicate_dates_in_source.toLocaleString()}</TDRight>
                        <TDRight>collapsed</TDRight>
                      </TR>
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">
                Weekday gaps include market holidays; without an exchange calendar they are reported as diagnostics, not errors.
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <div>
                <CardTitle>Recent observations</CardTitle>
                <CardDescription>Last 25 normalized closes. Export the full series above.</CardDescription>
              </div>
              <Button variant="outline" size="sm" onClick={exportSeries}><Download /> Export full CSV</Button>
            </CardHeader>
            <CardContent className="p-0">
              <TableWrap>
                <Table>
                  <THead>
                    <tr>
                      <TH>Date</TH>
                      <THRight>Close</THRight>
                      <THRight>Volume</THRight>
                      <THRight>Daily return</THRight>
                    </tr>
                  </THead>
                  <TBody>
                    {prices.prices.dates.slice(-25).reverse().map((date, reverseIndex) => {
                      const index = prices.prices.dates.length - 1 - reverseIndex;
                      const previous = index > 0 ? prices.prices.close[index - 1] : null;
                      const change = previous ? prices.prices.close[index] / previous - 1 : null;
                      return (
                        <TR key={date}>
                          <TD className="text-ink">{date}</TD>
                          <TDRight>{num(prices.prices.close[index], 3)}</TDRight>
                          <TDRight>{prices.prices.volume[index] == null ? "—" : Math.round(prices.prices.volume[index] as number).toLocaleString()}</TDRight>
                          <TDRight className={change == null ? "" : change >= 0 ? "text-positive" : "text-negative"}>{change == null ? "—" : signedPct(change)}</TDRight>
                        </TR>
                      );
                    })}
                  </TBody>
                </Table>
              </TableWrap>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
