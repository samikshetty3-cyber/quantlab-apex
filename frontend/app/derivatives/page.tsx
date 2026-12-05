"use client";

import { Calculator, Play } from "lucide-react";
import type { Data } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { ErrorBlock, LoadingBlock, Metric, MetricStrip, NoteList, PageHeader } from "@/components/analysis";
import { CHART_COLORS, Plot } from "@/components/plot";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TBody, TD, TDRight, TR, Table, TableWrap } from "@/components/ui/table";
import { num, pct, ratio } from "@/lib/format";
import type { OptionResult } from "@/lib/types";
import { useMutation } from "@/lib/use-api";

export default function DerivativesPage() {
  const [spot, setSpot] = useState(100);
  const [strike, setStrike] = useState(100);
  const [timeYears, setTimeYears] = useState(1);
  const [ratePct, setRatePct] = useState(4);
  const [volPct, setVolPct] = useState(20);
  const [divPct, setDivPct] = useState(0);
  const [optionType, setOptionType] = useState("call");
  const [impliedPrice, setImpliedPrice] = useState("10.45");
  const autoRun = useRef(false);
  const option = useMutation<Record<string, unknown>, OptionResult>("/v1/options/black-scholes");

  const run = () => {
    void option.run({
      spot,
      strike,
      time_years: timeYears,
      rate: ratePct / 100,
      volatility: volPct / 100,
      dividend_yield: divPct / 100,
      option_type: optionType,
      implied_price: impliedPrice.trim() === "" ? null : Number(impliedPrice),
    });
  };

  useEffect(() => {
    if (autoRun.current) return;
    autoRun.current = true;
    run();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const result = option.data;
  const sign = optionType === "call" ? 1 : -1;
  const grid = Array.from({ length: 41 }, (_, index) => spot * (0.5 + index * 0.025));
  const payoff = grid.map((value) => Math.max(0, sign * (value - strike)));
  const profit = payoff.map((value) => value - (result?.price ?? 0) * Math.exp(-ratePct / 100 * timeYears));

  const traces: Data[] = result
    ? [
        {
          type: "scatter",
          mode: "lines",
          name: "Intrinsic at expiry",
          x: grid,
          y: payoff,
          line: { color: CHART_COLORS.muted, width: 1.2, dash: "dot" },
          hovertemplate: "S_T %{x:.2f}<br>payoff %{y:.2f}<extra></extra>",
        },
        {
          type: "scatter",
          mode: "lines",
          name: "Profit after premium",
          x: grid,
          y: profit,
          line: { color: CHART_COLORS.accent, width: 1.8 },
          fill: "tozeroy",
          fillcolor: "rgba(17,153,168,0.08)",
          hovertemplate: "S_T %{x:.2f}<br>P/L %{y:.2f}<extra></extra>",
        },
      ]
    : [];

  return (
    <div>
      <PageHeader
        eyebrow="Module 08 · Derivatives"
        title="Option Pricing Workbench"
        description="Black-Scholes-Merton European option pricing with continuous dividend yield, full Greeks, put-call parity verification, and a numerical implied-volatility solver. Hypothetical inputs only; no market option quotes are bundled."
        actions={<Badge variant="outline">textbook model</Badge>}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[300px_1fr]">
        <Card className="h-fit">
          <CardHeader><CardTitle>Contract inputs</CardTitle><Calculator className="size-4 text-accent" aria-hidden /></CardHeader>
          <CardContent className="space-y-3">
            <Field label="Option type" htmlFor="opt-type"><Select id="opt-type" value={optionType} onChange={(event) => setOptionType(event.target.value)} options={[{ value: "call", label: "European call" }, { value: "put", label: "European put" }]} /></Field>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Spot" htmlFor="opt-spot"><Input id="opt-spot" type="number" min={0.01} step={1} value={spot} onChange={(e) => setSpot(Number(e.target.value))} /></Field>
              <Field label="Strike" htmlFor="opt-strike"><Input id="opt-strike" type="number" min={0.01} step={1} value={strike} onChange={(e) => setStrike(Number(e.target.value))} /></Field>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Maturity (years)" htmlFor="opt-time"><Input id="opt-time" type="number" min={0.0027} max={30} step={0.25} value={timeYears} onChange={(e) => setTimeYears(Number(e.target.value))} /></Field>
              <Field label="Risk-free (%)" htmlFor="opt-rate"><Input id="opt-rate" type="number" step={0.25} value={ratePct} onChange={(e) => setRatePct(Number(e.target.value))} /></Field>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <Field label="Volatility (%)" htmlFor="opt-vol"><Input id="opt-vol" type="number" min={0.1} max={300} step={0.5} value={volPct} onChange={(e) => setVolPct(Number(e.target.value))} /></Field>
              <Field label="Dividend (%)" htmlFor="opt-div"><Input id="opt-div" type="number" min={0} max={50} step={0.25} value={divPct} onChange={(e) => setDivPct(Number(e.target.value))} /></Field>
            </div>
            <Field label="Implied-vol target price" htmlFor="opt-iv" hint="Optional; solve σ from this premium."><Input id="opt-iv" type="number" min={0.01} step={0.01} value={impliedPrice} onChange={(e) => setImpliedPrice(e.target.value)} /></Field>
            <Button className="w-full" onClick={run} disabled={option.loading}><Play /> {option.loading ? "Pricing…" : "Price option"}</Button>
            <p className="text-[10px] leading-relaxed text-faint">
              Uses the risk-neutral GBM assumption with constant rate and volatility. Real option markets exhibit skew, jumps, stochastic volatility, and discrete dividends.
            </p>
          </CardContent>
        </Card>

        <div className="min-w-0">
          {option.error ? <div className="mb-4"><ErrorBlock message={option.error} onRetry={run} /></div> : null}
          {option.loading && !result ? <LoadingBlock label="Solving Black-Scholes and Greeks…" /> : null}
          {result ? (
            <>
              <MetricStrip>
                <Metric label="Model price" value={num(result.price, 4)} sub={`${result.inputs.option_type} · K ${num(result.inputs.strike)}`} />
                <Metric label="Delta" value={ratio(result.greeks.delta, 4)} sub="∂V/∂S" />
                <Metric label="Gamma" value={ratio(result.greeks.gamma, 4)} sub="∂²V/∂S²" />
                <Metric label="Vega" value={num(result.greeks.vega_per_1_percentage_point, 4)} sub="per 1 vol point" />
                <Metric label="Theta / day" value={num(result.greeks.theta_per_calendar_day, 4)} sub="calendar-day decay" />
                <Metric label="Parity gap" value={num(result.put_call_parity.difference, 10)} tone="positive" sub="call − put identity" />
              </MetricStrip>

              <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-3">
                <Card className="xl:col-span-2">
                  <CardHeader><div><CardTitle>Expiry payoff and profit</CardTitle><CardDescription>Premium paid/received at inception, discounted at the risk-free rate for the profit line.</CardDescription></div><Badge variant="accent">at maturity</Badge></CardHeader>
                  <CardContent className="pt-2">
                    <Plot data={traces} height={330} ariaLabel={`${optionType} payoff and profit at expiry`} layout={{ xaxis: { title: { text: "Underlying at expiry", font: { size: 10 } } }, yaxis: { title: { text: "Value", font: { size: 10 } } }, margin: { l: 52, r: 12, t: 8, b: 38 } }} />
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader><CardTitle>Greeks detail</CardTitle><Badge variant="outline">per unit</Badge></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap><Table><TBody>
                      {[
                        ["d1", ratio(result.d1, 6)],
                        ["d2", ratio(result.d2, 6)],
                        ["Delta", ratio(result.greeks.delta, 6)],
                        ["Gamma", ratio(result.greeks.gamma, 6)],
                        ["Vega / 1.00 vol", ratio(result.greeks.vega_per_1_00_vol, 6)],
                        ["Vega / 1 vol pt", ratio(result.greeks.vega_per_1_percentage_point, 6)],
                        ["Theta / year", ratio(result.greeks.theta_per_year, 6)],
                        ["Theta / day", ratio(result.greeks.theta_per_calendar_day, 6)],
                        ["Rho / 1.00 rate", ratio(result.greeks.rho_per_1_00_rate, 6)],
                        ["Rho / 1 rate pt", ratio(result.greeks.rho_per_1_percentage_point, 6)],
                        ["DF rate", ratio(result.discount_factor_rate, 6)],
                        ["DF dividend", ratio(result.discount_factor_dividend, 6)],
                      ].map(([label, value]) => (<TR key={label}><TD className="text-faint">{label}</TD><TDRight className="text-ink">{value}</TDRight></TR>))}
                    </TBody></Table></TableWrap>
                  </CardContent>
                </Card>
              </div>

              <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card>
                  <CardHeader><div><CardTitle>Put-call parity</CardTitle><CardDescription>C − P = S·e^(−qT) − K·e^(−rT). The gap should be numerical zero.</CardDescription></div></CardHeader>
                  <CardContent className="p-0">
                    <TableWrap><Table><TBody>
                      {[
                        ["Call value", num(result.put_call_parity.call_value, 6)],
                        ["Put value", num(result.put_call_parity.put_value, 6)],
                        ["Call − put", num(result.put_call_parity.call_minus_put, 8)],
                        ["S·e^(−qT) − K·e^(−rT)", num(result.put_call_parity.spot_discounted_minus_strike_discounted, 8)],
                        ["Difference", num(result.put_call_parity.difference, 10)],
                      ].map(([label, value]) => (<TR key={label}><TD className="text-faint">{label}</TD><TDRight className="text-ink">{value}</TDRight></TR>))}
                    </TBody></Table></TableWrap>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader><div><CardTitle>Implied volatility</CardTitle><CardDescription>Bisection solve on the same pricing function. The target is a user-supplied arbitrary premium.</CardDescription></div><Badge variant="outline">{result.implied_volatility ? "solved" : "not requested"}</Badge></CardHeader>
                  <CardContent>
                    {result.implied_volatility ? (
                      <div className="grid grid-cols-2 gap-2 text-[11px]">
                        <div className="border border-line bg-panel p-2"><div className="text-faint">Implied σ</div><div className="tnum mt-1 text-lg text-accent">{pct(result.implied_volatility.implied_volatility, 4)}</div></div>
                        <div className="border border-line bg-panel p-2"><div className="text-faint">Repriced</div><div className="tnum mt-1 text-lg text-ink">{num(result.implied_volatility.repriced_value, 4)}</div></div>
                        <div className="border border-line bg-panel p-2"><div className="text-faint">Target</div><div className="tnum mt-1 text-ink">{num(result.implied_volatility.target_price, 4)}</div></div>
                        <div className="border border-line bg-panel p-2"><div className="text-faint">Iterations</div><div className="tnum mt-1 text-ink">{result.implied_volatility.iterations}</div></div>
                        <p className="col-span-2 text-[9px] leading-relaxed text-faint">{result.implied_volatility.note}</p>
                      </div>
                    ) : (
                      <p className="text-[11px] text-faint">Enter a target premium to solve for implied volatility.</p>
                    )}
                  </CardContent>
                </Card>
              </div>

              <Card className="mt-4">
                <CardHeader><CardTitle>Assumptions & limitations</CardTitle><Badge variant="warning">educational</Badge></CardHeader>
                <CardContent className="grid gap-3 md:grid-cols-2"><NoteList notes={result.assumptions} /><NoteList notes={["No arbitrage, continuous trading, and frictionless markets.", "Constant volatility is empirically false; implied-vol skew is not modeled.", "European exercise only; American options require different methods.", "No counterparty, liquidity, margin, or funding-risk modeling."]} title="Practical limits" /></CardContent>
              </Card>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
