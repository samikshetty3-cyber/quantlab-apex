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
import { CheckboxRow, Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { TBody, TD, TDRight, TH, THRight, THead, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio, signedPct } from "@/lib/format";
import type { AssetList, FactorResult } from "@/lib/types";
import { useApi, useMutation } from "@/lib/use-api";

const ALL_FACTORS = ["MKT", "SMB", "HML", "RMW", "CMA", "MOM"] as const;
const FACTOR_COLORS: Record<string, string> = {
  MKT: CHART_COLORS.accent,
  SMB: CHART_COLORS.positive,
  HML: CHART_COLORS.warning,
  RMW: CHART_COLORS.violet,
  CMA: CHART_COLORS.negative,
  MOM: CHART_COLORS.faint,
};

export default function FactorsPage() {
  const [ticker, setTicker] = useState("QLX-ALPHA");
  const [start, setStart] = useState("2010-01-01");
  const [end, setEnd] = useState("2024-12-31");
  const [riskFreePct, setRiskFreePct] = useState(2);
  const [lookback, setLookback] = useState(126);
  const [factors, setFactors] = useState<string[]>(["MKT", "SMB", "HML", "RMW", "CMA"]);
  const autoRun = useRef(false);
  const assetsQuery = useApi<AssetList>("/v1/market/assets");
  const regression = useMutation<Record<string, unknown>, FactorResult>("/v1/factors/regress");
  const assets = assetsQuery.data?.assets ?? [];

  const run = () => {
    void regression.run({
      ticker,
      start,
      end,
      risk_free: riskFreePct / 100,
      momentum_lookback: lookback,
      factors: factors.length ? factors : ["MKT"],
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = regression.data;

  const loadingTraces: Data[] = result
    ? [
        {
          type: "bar",
          x: result.loadings.filter((row) => row.factor !== "const").map((row) => row.factor),
          y: result.loadings.filter((row) => row.factor !== "const").map((row) => row.coefficient),
          error_y: {
            type: "data",
            symmetric: false,
            array: result.loadings.filter((row) => row.factor !== "const").map((row) => row.ci_high - row.coefficient),
            arrayminus: result.loadings.filter((row) => row.factor !== "const").map((row) => row.coefficient - row.ci_low),
            color: CHART_COLORS.muted,
            thickness: 1,
            width: 3,
          },
          marker: {
            color: result.loadings
              .filter((row) => row.factor !== "const")
              .map((row) => (row.significant_5pct ? "rgba(61,214,232,0.7)" : "rgba(93,111,134,0.6)")),
            line: { color: CHART_COLORS.accent, width: 0.4 },
          },
          hovertemplate: "%{x}<br>β %{y:.3f}<extra></extra>",
          name: "Loading",
        },
      ]
    : [];

  const residualTraces: Data[] = result
    ? [
        {
          type: "bar",
          x: result.residual_histogram.bin_centers,
          y: result.residual_histogram.counts,
          marker: { color: "rgba(224, 180, 76, 0.45)", line: { color: CHART_COLORS.warning, width: 0.4 } },
          hovertemplate: "residual %{x:.4f}<br>%{y} days<extra></extra>",
          name: "Residuals",
        },
      ]
    : [];

  const corrTraces: Data[] = result
    ? [
        {
          type: "heatmap",
          z: result.factor_correlation.matrix,
          x: result.factor_correlation.factors,
          y: result.factor_correlation.factors,
          zmin: -1,
          zmax: 1,
          colorscale: [
            [0, "#5a2a30"],
            [0.5, "#0d1624"],
            [1, "#15515c"],
          ],
          text: result.factor_correlation.matrix.map((row) => row.map((value) => value.toFixed(2))),
          texttemplate: "%{text}",
          textfont: { size: 10, color: "#e7eef7" },
          hovertemplate: "%{y} / %{x}<br>ρ = %{z:.3f}<extra></extra>",
          colorbar: { thickness: 7, tickfont: { size: 8 }, outlinewidth: 0, len: 0.75 },
        } as unknown as Data,
      ]
    : [];

  const maxVif = result
    ? Math.max(...Object.values(result.diagnostics.variance_inflation_factors).map((value) => value ?? 0))
    : 0;

  const rollingTraces: Data[] = result
    ? Object.entries(result.rolling_exposures.series).map(([factor, values]) => ({
        type: "scatter",
        mode: "lines",
        name: factor,
        x: result.rolling_exposures.dates,
        y: values,
        line: { color: FACTOR_COLORS[factor] ?? CHART_COLORS.muted, width: 1.2 },
        hovertemplate: `%{x}<br>β %{y:.3f}<extra>${factor}</extra>`,
      }))
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 07 · Factor models"
        title="Factor Research"
        description="Regress an asset's excess returns on market, size, value, and momentum factors constructed from the research universe. Newey-West HAC standard errors, 95% confidence intervals, model diagnostics, and collinearity checks are reported."
        actions={<Badge variant="outline">OLS · HAC</Badge>}
      />

      <div className="mb-4 rounded-md border border-line bg-surface px-3 py-2.5">
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-6">
          <Field label="Asset" htmlFor="factor-asset" className="lg:col-span-2">
            <AssetSelect id="factor-asset" assets={assets} value={ticker} onChange={setTicker} />
          </Field>
          <Field label="Start" htmlFor="factor-start">
            <Input id="factor-start" type="date" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
          </Field>
          <Field label="End" htmlFor="factor-end">
            <Input id="factor-end" type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
          </Field>
          <Field label="Risk-free (%)" htmlFor="factor-rf">
            <Input id="factor-rf" type="number" min={-10} max={50} step={0.25} value={riskFreePct} onChange={(e) => setRiskFreePct(Number(e.target.value))} />
          </Field>
          <Field label="Momentum lookback" htmlFor="factor-lookback">
            <Input id="factor-lookback" type="number" min={20} max={504} value={lookback} onChange={(e) => setLookback(Number(e.target.value))} />
          </Field>
        </div>
        <div className="mt-2 flex flex-col gap-2 border-t border-line pt-2 sm:flex-row sm:items-center">
          <span className="label-caps shrink-0">Factors</span>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {ALL_FACTORS.map((factor) => (
              <CheckboxRow
                key={factor}
                label={factor}
                checked={factors.includes(factor)}
                disabled={factor === "MKT"}
                onChange={(checked) => {
                  if (factor === "MKT") return;
                  setFactors((current) =>
                    checked ? [...current, factor] : current.filter((value) => value !== factor),
                  );
                }}
              />
            ))}
          </div>
          <Button className="sm:ml-auto" onClick={run} disabled={regression.loading || start > end}>
            <Play /> {regression.loading ? "Estimating…" : "Run regression"}
          </Button>
        </div>
        <p className="mt-2 text-[10px] leading-relaxed text-faint">
          MKT is always included. SMB, HML, RMW, and CMA use static size, value, profitability, and investment metadata
          from the synthetic universe; MOM is a trailing long-short portfolio with a one-day signal lag. Metadata-based
          sorts are illustrative and are not the published Fama-French factors.
        </p>
      </div>

      {regression.error ? <div className="mb-4"><ErrorBlock message={regression.error} onRetry={run} /></div> : null}
      {regression.loading && !result ? <LoadingBlock label="Constructing factors and fitting the regression…" /> : null}

      {result ? (
        <>
          <MetricStrip>
            <Metric label="R²" value={pct(result.fit.r_squared, 1)} sub={`adj. ${pct(result.fit.adjusted_r_squared, 1)}`} />
            <Metric label="Annualized alpha" value={signedPct(result.model.alpha_annualized)} sub={`${result.ticker} excess`} />
            <Metric label="F-statistic p-value" value={num(result.fit.f_pvalue, 4)} sub={`${result.window.observations.toLocaleString()} obs`} />
            <Metric label="Durbin-Watson" value={ratio(result.diagnostics.durbin_watson)} sub="2 ≈ no autocorrelation" />
            <Metric label="Max VIF" value={num(maxVif, 1)} sub={maxVif > 10 ? "collinearity warning" : "below 10"} />
            <Metric label="HAC lags" value={String(result.model.hac_maxlags)} sub="Newey-West" />
          </MetricStrip>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
            <Card className="xl:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Factor loadings</CardTitle>
                  <CardDescription>Point estimates with 95% Newey-West confidence intervals.</CardDescription>
                </div>
                <Badge variant="outline">β per unit factor</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={loadingTraces}
                  height={300}
                  ariaLabel="Factor loading estimates with confidence intervals"
                  layout={{
                    yaxis: { title: { text: "Coefficient", font: { size: 10 } }, zeroline: true, zerolinecolor: "#2a3d57" },
                    margin: { l: 52, r: 12, t: 8, b: 34 },
                  }}
                />
              </CardContent>
              <DataProvenance notice={result.data_notice} />
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Factor correlation</CardTitle>
                  <CardDescription>Correlation of the constructed factor return series.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={corrTraces}
                  height={300}
                  ariaLabel="Factor correlation heatmap"
                  layout={{ margin: { l: 58, r: 10, t: 10, b: 48 }, xaxis: { tickangle: -35 }, yaxis: { autorange: "reversed" } }}
                />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Coefficient table</CardTitle>
                  <CardDescription>Two-sided p-values; significance at the 5% level is highlighted.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Term</TH>
                        <THRight>Coef.</THRight>
                        <THRight>Std err</THRight>
                        <THRight>t</THRight>
                        <THRight>p-value</THRight>
                        <THRight>95% CI</THRight>
                      </tr>
                    </THead>
                    <TBody>
                      {result.loadings.map((row) => (
                        <TR key={row.factor}>
                          <TD className="font-mono text-[10px] text-ink">
                            {row.factor}
                            {row.significant_5pct ? <span className="ml-1.5 text-accent">*</span> : null}
                          </TD>
                          <TDRight className="text-ink">{num(row.coefficient, 4)}</TDRight>
                          <TDRight>{num(row.std_error, 4)}</TDRight>
                          <TDRight>{num(row.t_stat, 2)}</TDRight>
                          <TDRight>{num(row.p_value, 4)}</TDRight>
                          <TDRight>
                            [{num(row.ci_low, 3)}, {num(row.ci_high, 3)}]
                          </TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[10px] text-faint">
                * significant at 5%. Alpha is the intercept; annualization multiplies by 252. HAC errors are robust to
                heteroskedasticity and autocorrelation but not to omitted-variable bias.
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div>
                  <CardTitle>Model diagnostics</CardTitle>
                  <CardDescription>Residual behavior and regressor conditioning.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <TBody>
                      {[
                        ["Observations", num(result.window.observations, 0)],
                        ["R² / adjusted R²", `${pct(result.fit.r_squared, 2)} / ${pct(result.fit.adjusted_r_squared, 2)}`],
                        ["F-statistic", num(result.fit.f_statistic, 2)],
                        ["F p-value", num(result.fit.f_pvalue, 4)],
                        ["Residual std error", num(result.fit.residual_std_error, 5)],
                        ["AIC / BIC", `${num(result.fit.aic, 1)} / ${num(result.fit.bic, 1)}`],
                        ["Jarque-Bera p-value", num(result.diagnostics.jarque_bera_pvalue, 4)],
                        ["Residuals normal (5%)", result.diagnostics.jarque_bera_normal_residuals_5pct ? "yes" : "no"],
                        ["Durbin-Watson", num(result.diagnostics.durbin_watson, 3)],
                        ["Breusch-Pagan p-value", num(result.diagnostics.breusch_pagan_pvalue, 4)],
                        ["Condition number", num(result.diagnostics.condition_number, 1)],
                      ].map(([label, value]) => (
                        <TR key={label}>
                          <TD className="text-faint">{label}</TD>
                          <TDRight className="text-ink">{value}</TDRight>
                        </TR>
                      ))}
                    </TBody>
                  </Table>
                </TableWrap>
                <div className="border-t border-line px-4 py-2.5">
                  <div className="label-caps mb-1">Variance inflation factors</div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-[10px] text-muted">
                    {Object.entries(result.diagnostics.variance_inflation_factors).map(([factor, value]) => (
                      <span key={factor}>
                        {factor}: <span className="tnum text-ink">{num(value, 2)}</span>
                      </span>
                    ))}
                  </div>
                </div>
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <div>
                  <CardTitle>Factor return statistics</CardTitle>
                  <CardDescription>Annualized mean and volatility of each factor, in-sample.</CardDescription>
                </div>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap>
                  <Table>
                    <THead>
                      <tr>
                        <TH>Factor</TH>
                        <THRight>Mean (ann.)</THRight>
                        <THRight>Volatility</THRight>
                        <THRight>Sharpe</THRight>
                        <TH>Construction</TH>
                      </tr>
                    </THead>
                    <TBody>
                      {result.factor_statistics.map((row) => (
                        <TR key={row.factor}>
                          <TD className="font-mono text-[10px] text-ink">{row.factor}</TD>
                          <TDRight>{signedPct(row.mean_annualized)}</TDRight>
                          <TDRight>{pct(row.annualized_volatility)}</TDRight>
                          <TDRight>{ratio(row.sharpe)}</TDRight>
                          <TD className="max-w-[320px] whitespace-normal text-[10px] text-faint">
                            {result.factor_definitions[row.factor]?.construction}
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
                <CardTitle>Residual distribution</CardTitle>
                <Badge variant="outline">daily</Badge>
              </CardHeader>
              <CardContent className="pt-2">
                <Plot
                  data={residualTraces}
                  height={250}
                  ariaLabel="Histogram of regression residuals"
                  layout={{
                    bargap: 0.05,
                    xaxis: { title: { text: "Residual", font: { size: 10 } } },
                    yaxis: { title: { text: "Days", font: { size: 10 } } },
                    margin: { l: 42, r: 10, t: 8, b: 32 },
                  }}
                />
              </CardContent>
            </Card>
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <div><CardTitle>Chronological model comparison</CardTitle><CardDescription>CAPM, three-factor, five-factor, and momentum specifications estimated on the same training window, then scored on a later test window. The test set never selects the model.</CardDescription></div>
                <Badge variant="outline">{result.model_comparison.rows.length} models</Badge>
              </CardHeader>
              <CardContent className="p-0">
                <TableWrap><Table><THead><tr><TH>Model</TH><THRight>Train R²</THRight><THRight>Adj R²</THRight><THRight>OOS R²</THRight><THRight>OOS RMSE</THRight><THRight>α p</THRight></tr></THead><TBody>
                  {result.model_comparison.rows.map((row) => (<TR key={row.model} className={row.model === result.model_comparison.best_oos ? "bg-accent-soft/40" : ""}><TD className="text-ink">{row.model}</TD><TDRight>{ratio(row.r_squared, 3)}</TDRight><TDRight>{ratio(row.adjusted_r_squared, 3)}</TDRight><TDRight className={(row.oos_r_squared ?? 0) < 0 ? "text-negative" : "text-positive"}>{ratio(row.oos_r_squared, 3)}</TDRight><TDRight>{ratio(row.oos_rmse, 5)}</TDRight><TDRight>{ratio(row.alpha_p_value, 3)}</TDRight></TR>))}
                </TBody></Table></TableWrap>
              </CardContent>
              <CardContent className="border-t border-line py-2 text-[9px] leading-relaxed text-faint">{result.model_comparison.caveat}</CardContent>
            </Card>

            <Card>
              <CardHeader>
                <div><CardTitle>Rolling factor exposures</CardTitle><CardDescription>{result.rolling_exposures.window}-session rolling OLS loadings. Unstable signs across windows are common and should not be read as precise time-varying betas.</CardDescription></div>
                <Badge variant="outline">{result.rolling_exposures.dates.length.toLocaleString()} estimates</Badge>
              </CardHeader>
              <CardContent className="pt-2"><Plot data={rollingTraces} height={300} ariaLabel="Rolling factor exposures" layout={{ yaxis: { title: { text: "Coefficient", font: { size: 10 } } }, xaxis: { type: "date", tickformat: "%Y" }, margin: { l: 52, r: 12, t: 8, b: 30 } }} /></CardContent>
              <CardContent className="border-t border-line py-2">
                <div className="grid grid-cols-2 gap-x-4 gap-y-1 text-[10px] sm:grid-cols-3">
                  {result.rolling_exposures.summary.map((row) => (<div key={row.factor} className="flex items-baseline justify-between gap-1"><span className="text-faint">{row.factor}</span><span className="tnum text-ink">{ratio(row.current, 2)} <span className="text-[9px] text-faint">[{ratio(row.min, 2)}, {ratio(row.max, 2)}]</span></span></div>))}
                </div>
                <p className="mt-2 text-[9px] leading-relaxed text-faint">{result.rolling_exposures.note}</p>
              </CardContent>
            </Card>
          </div>

          <Card className="mt-4">
            <CardHeader>
              <CardTitle>Specification, methodology & limitations</CardTitle>
              <Badge variant="outline">confidence 95%</Badge>
            </CardHeader>
            <CardContent className="space-y-3">
              <code className="block overflow-x-auto border border-line bg-input px-3 py-2 font-mono text-[10px] text-muted">
                {result.model.specification}
              </code>
              <div className="grid gap-3 md:grid-cols-2">
                <NoteList notes={result.notes} title="Statistical notes" />
                <NoteList
                  notes={[
                    "Synthetic factor portfolios are constructed from five assets; they are not the Fama-French factors.",
                    "Static size/style classifications introduce classification and survivorship-style biases.",
                    "In-sample loadings may differ materially out-of-sample; statistical significance is not economic significance.",
                  ]}
                  title="Limitations"
                />
              </div>
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
