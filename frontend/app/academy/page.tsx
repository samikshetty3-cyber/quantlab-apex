"use client";

import { BookOpen, CheckCircle2, GraduationCap, XCircle } from "lucide-react";
import { useMemo, useState } from "react";

import { PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { pct, ratio } from "@/lib/format";
import { GLOSSARY } from "@/lib/glossary";

type Lesson = {
  id: string;
  title: string;
  level: "Foundations" | "Core" | "Advanced";
  summary: string;
  formula: string;
  variables: string[];
  body: string[];
  worked: string[];
  check: { question: string; options: string[]; answer: number; explanation: string };
};

const LESSONS: Lesson[] = [
  {
    id: "returns",
    title: "Returns and compounding",
    level: "Foundations",
    summary: "Why simple and log returns differ, and when each is appropriate.",
    formula: "r_t = P_t / P_{t-1} − 1        r^log_t = ln(P_t / P_{t-1})",
    variables: ["P_t = price or value at time t", "r_t = simple net return", "r^log_t = continuously compounded return"],
    body: [
      "Simple returns aggregate across assets by weighting: a portfolio return is the weighted average of its holdings' simple returns. Log returns aggregate across time by addition, which is why they are convenient for multi-period statistics.",
      "The two are not interchangeable. A simple return of −50% requires a +100% gain to recover; log returns are symmetric in the sense that ln(0.5) = −ln(2). Neither rescues an investor from the arithmetic of losses.",
      "Annualization is a convention, not a discovery. Multiplying a mean daily log return by 252 is exact for compounded log growth; multiplying a simple mean by 252 is only an approximation. Volatility scaling by √252 assumes roughly independent returns.",
    ],
    worked: [
      "Price 100 → 110: simple return = 0.10 (10%), log return = ln(1.10) = 0.09531.",
      "A 10% loss then a 10% gain leaves 0.90 × 1.10 = 0.99, a −1% terminal return.",
      "Daily volatility 1.2% annualizes to 0.012 × √252 = 19.05% under the i.i.d. convention.",
    ],
    check: { question: "A price falls 50% and then rises 50%. What is the terminal simple return?", options: ["0%", "−25%", "+25%", "−50%"], answer: 1, explanation: "0.50 × 1.50 = 0.75, so the terminal return is −25%. Returns compound multiplicatively." },
  },
  {
    id: "risk",
    title: "Risk-adjusted performance",
    level: "Core",
    summary: "Sharpe, Sortino, drawdowns, and the assumptions hidden inside them.",
    formula: "Sharpe = (R_p − R_f) / σ_p        Sortino = (R_p − R_f) / σ_downside",
    variables: ["R_p = annualized portfolio return", "R_f = risk-free rate", "σ_p = annualized standard deviation", "σ_downside = deviation of returns below a target"],
    body: [
      "The Sharpe ratio rewards excess return per unit of total volatility. It treats upside and downside volatility identically and assumes returns are reasonably described by mean and variance. Fat tails, skew, and serial correlation weaken that interpretation.",
      "Sortino replaces total volatility with downside deviation, which matches the common intuition that upside surprises are not risk. The target matters: using zero, the risk-free rate, or a required return produces different denominators.",
      "Maximum drawdown is path-dependent. It measures the largest peak-to-trough decline, not the probability of ruin or the time to recover. Calmar divides annualized return by absolute max drawdown, so a single crisis can dominate the statistic.",
    ],
    worked: [
      "Excess return 8%, volatility 16% → Sharpe = 0.50.",
      "Excess return 8%, downside deviation 10% → Sortino = 0.80.",
      "Equity 100 → 70 → 105: max drawdown = −30%; recovery requires +50% from the trough.",
    ],
    check: { question: "Which statement about maximum drawdown is correct?", options: ["It measures daily volatility", "It is independent of the sample path", "It is the largest peak-to-trough decline observed", "It guarantees recovery"], answer: 2, explanation: "Drawdown is path-dependent and reports the worst observed decline in the sample; it says nothing about future recovery." },
  },
  {
    id: "diversification",
    title: "Correlation and diversification",
    level: "Core",
    summary: "Portfolio variance is not the average of asset variances.",
    formula: "σ_p² = Σ_i Σ_j w_i w_j σ_i σ_j ρ_ij",
    variables: ["w_i = portfolio weight", "σ_i = asset volatility", "ρ_ij = pairwise correlation"],
    body: [
      "For two assets, portfolio variance is w₁²σ₁² + w₂²σ₂² + 2w₁w₂ρσ₁σ₂. The cross term is where diversification lives. With ρ = 1 there is no risk reduction beyond averaging; with ρ = −1 a zero-variance combination may exist before constraints.",
      "Correlations are unstable and tend to rise in crises. A covariance matrix estimated during calm markets can understate joint losses. Shrinkage, factor models, and scenario analysis are attempts to address estimation error, not eliminations of it.",
      "Risk contributions decompose total variance. An asset can have a small weight and a large risk contribution if its volatility or correlation is high. Equal weight is not equal risk.",
    ],
    worked: [
      "Two assets, equal weights, σ = 20% each, ρ = 0.3: σ_p² = 0.25·0.04 + 0.25·0.04 + 2·0.25·0.3·0.04 = 0.026, σ_p = 16.1%.",
      "Same inputs with ρ = 1: σ_p = 20%, exactly the weighted average.",
    ],
    check: { question: "Two equally weighted assets have 20% volatility and correlation 1.0. Portfolio volatility is:", options: ["10%", "14.1%", "20%", "40%"], answer: 2, explanation: "With perfect positive correlation, weighted volatilities add linearly: 0.5×20% + 0.5×20% = 20%." },
  },
  {
    id: "regression",
    title: "Factor regression",
    level: "Advanced",
    summary: "OLS, robust errors, and what R² does not tell you.",
    formula: "r_t − r_f = α + Σ_k β_k F_{k,t} + ε_t",
    variables: ["α = intercept (annualized in QuantLab)", "β_k = exposure to factor k", "ε_t = residual return"],
    body: [
      "A factor model asks how much of a strategy's return co-moves with documented factors. The intercept is the average return left unexplained by those exposures. A positive alpha is evidence conditional on the model, not proof of skill.",
      "Classical OLS standard errors assume homoskedastic, uncorrelated errors. Financial residuals are often heteroskedastic and autocorrelated, so QuantLab reports HAC (Newey-West) errors. Coefficients do not change; standard errors and p-values do.",
      "Multicollinearity inflates coefficient variance. Variance inflation factors and the condition number diagnose it. High R² with unstable signs across specifications is a warning, not a triumph.",
    ],
    worked: [
      "If β_MKT = 1.2 and the market falls 10%, the model predicts a −12% market component before alpha and other factors.",
      "A t-statistic of 2.0 is roughly a two-sided 5% result in large samples; it is not the probability the hypothesis is true.",
    ],
    check: { question: "HAC standard errors primarily address:", options: ["Bias in the coefficients", "Heteroskedasticity and autocorrelation in residuals", "Missing factors", "Survivorship bias"], answer: 1, explanation: "HAC estimates change standard errors and inference, not the OLS point estimates themselves." },
  },
  {
    id: "backtest",
    title: "Backtest bias",
    level: "Core",
    summary: "Look-ahead, survivorship, data snooping, and realistic execution.",
    formula: "Signal_t uses information available at or before t; position is executed at t+1.",
    variables: ["Signal_t = rule evaluated on bar t", "Execution = next available price after the decision"],
    body: [
      "Look-ahead bias occurs when a signal uses data that was not available at decision time. QuantLab lags signals one bar and asserts this behavior in tests. Even a one-bar lag can be optimistic if the close is not tradable at scale.",
      "Survivorship bias arises when the dataset excludes delisted or failed companies. The bundled equities are synthetic and do not model delisting; this is a documented limitation, not a hidden correction.",
      "Data snooping is the inflation of apparent performance from trying many configurations. Walk-forward selection, held-out test windows, and deflated Sharpe ratios reduce but do not eliminate it. Transaction costs, slippage, borrow constraints, taxes, and capacity are separate frictions.",
    ],
    worked: [
      "Testing 100 independent strategies at a 5% threshold yields about 5 false positives by chance even with no skill.",
      "A strategy trading 50% of capital per rebalance at 10 bps costs roughly 5 bps per rebalance before slippage.",
    ],
    check: { question: "Which practice most directly reduces look-ahead bias?", options: ["Using more history", "Lagging signals to information available at decision time", "Removing transaction costs", "Optimizing on the test set"], answer: 1, explanation: "The timing of information relative to execution is the defining issue; extra history does not fix a leak." },
  },
  {
    id: "ml",
    title: "Machine learning limits",
    level: "Advanced",
    summary: "Chronological validation, leakage, and why accuracy can mislead.",
    formula: "Train on [t₀, t₁); purge; test on [t₂, t₃), with t₂ > t₁.",
    variables: ["Purge = gap removing overlapping labels", "CV = cross-validation within the training window only"],
    body: [
      "Random k-fold cross-validation leaks future information into the past for time series. QuantLab uses expanding time-series splits, a purge gap, and a strictly later test window. Scaling and feature selection are fit inside each training fold.",
      "A classifier can achieve high accuracy by always predicting the majority class. Compare against a naive baseline and inspect precision, recall, F1, and calibration. For return regression, out-of-sample R² is often negative even when in-sample fit looks strong.",
      "Feature importance is not causality. Permutation importance measures reliance on a feature under the model and dataset; correlated features share credit. Financial ML also faces low signal-to-noise, regime change, and non-stationarity.",
    ],
    worked: [
      "If 54% of days are positive, always predicting up gives 54% accuracy. A model at 53% is worse than the baseline despite looking better than a coin flip.",
      "A three-day forward label requires purging at least the label horizon at the train/test boundary.",
    ],
    check: { question: "Why is random k-fold CV inappropriate for overlapping financial time series?", options: ["It is too slow", "It can train on future observations relative to test folds", "It cannot handle numeric data", "It always underfits"], answer: 1, explanation: "Random folds mix past and future, leaking information and inflating measured performance." },
  },
  {
    id: "simulation",
    title: "Monte Carlo and uncertainty",
    level: "Core",
    summary: "Seeds, sampling error, and the difference between a model and a forecast.",
    formula: "S_T = S_0 · exp((μ − ½σ²)T + σ√T · Z),  Z ~ N(0,1)",
    variables: ["μ = expected log drift", "σ = volatility", "T = horizon in years", "Z = standard normal draw"],
    body: [
      "Geometric Brownian motion assumes constant drift and volatility, independent normal log returns, and no jumps. Those assumptions are false in markets. Simulation output describes the model, not the future.",
      "Monte Carlo error shrinks with √N. QuantLab reports convergence diagnostics and a relative standard error. A different seed should change the estimate slightly; a large change signals too few paths.",
      "Historical bootstrap resamples observed returns, preserving empirical fat tails but assuming the past distribution is representative. Block bootstrap preserves some short-range dependence. Neither creates new crisis scenarios that are absent from the sample.",
    ],
    worked: [
      "μ = 8%, σ = 20%, T = 1: the median terminal multiple is exp(0.08 − 0.02) = 1.061.",
      "With 2,000 paths, the standard error of the mean is roughly σ_terminal / √2000.",
    ],
    check: { question: "A 95% confidence band from a GBM simulation tells you:", options: ["The true future range with 95% certainty", "The range implied by the model and its assumptions", "A guaranteed minimum return", "The optimal portfolio"], answer: 1, explanation: "It is a model-implied interval, conditional on assumptions and estimated parameters—not a forecast guarantee." },
  },
  {
    id: "reproducibility",
    title: "Research reproducibility",
    level: "Foundations",
    summary: "Data fingerprints, seeds, manifests, and honest reporting.",
    formula: "Result = f(data version, parameters, code version, random seed)",
    variables: ["Data version = content fingerprint", "Parameters = explicit configuration", "Seed = deterministic randomness"],
    body: [
      "A result is reproducible when another person can recover the same inputs and method. QuantLab records dataset SHA-256 fingerprints, package versions, parameters, seeds, and artifact hashes in research manifests.",
      "Reproducibility is not validity. A flawed method can be perfectly reproducible. Scientific reporting also requires assumptions, limitations, multiple-testing context, and negative results.",
      "Do not treat revised macroeconomic data as if it were known in real time. QuantLab's macro snapshot is a current-vintage public download; it is unsuitable for point-in-time macro backtests without vintage data.",
    ],
    worked: [
      "Changing the bootstrap seed from 42 to 7 should produce similar intervals if the number of simulations is adequate.",
      "If a dataset fingerprint changes, previously reported results are not byte-reproducible even if the ticker is unchanged.",
    ],
    check: { question: "Which item is least sufficient for reproducibility on its own?", options: ["Dataset fingerprint", "Random seed", "A chart screenshot", "Parameter values"], answer: 2, explanation: "A screenshot does not let anyone reconstruct the inputs, code, and method." },
  },
];


export default function AcademyPage() {
  const [activeId, setActiveId] = useState(LESSONS[0].id);
  const [selected, setSelected] = useState<Record<string, number>>({});
  const [startPrice, setStartPrice] = useState(100);
  const [endPrice, setEndPrice] = useState(121);
  const [years, setYears] = useState(2);
  const [glossaryQuery, setGlossaryQuery] = useState("");
  const active = LESSONS.find((lesson) => lesson.id === activeId) ?? LESSONS[0];

  const simple = endPrice / startPrice - 1;
  const logReturn = Math.log(endPrice / startPrice);
  const cagr = Math.pow(endPrice / startPrice, 1 / Math.max(years, 0.01)) - 1;
  const entries = useMemo(() => {
    const term = glossaryQuery.trim().toLowerCase();
    if (!term) return GLOSSARY.slice(0, 12);
    return GLOSSARY.filter((entry) => entry.term.toLowerCase().includes(term) || entry.short.toLowerCase().includes(term) || entry.detail.toLowerCase().includes(term));
  }, [glossaryQuery]);

  const answered = Object.keys(selected).length;
  const correct = LESSONS.filter((lesson) => selected[lesson.id] === lesson.check.answer).length;

  return (
    <div>
      <PageHeader
        eyebrow="Module 14 · Education"
        title="Quant Academy"
        description="The mathematics behind the terminal, written for advanced high-school and undergraduate finance students, with optional technical depth. Every worked example is computed here; every knowledge check explains the reasoning."
        actions={<><Badge variant="outline">{LESSONS.length} lessons</Badge><Badge variant="accent">{answered ? `${correct}/${answered} correct` : "not started"}</Badge></>}
      />

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-[250px_1fr]">
        <div className="space-y-4">
          <Card className="h-fit">
            <CardHeader><CardTitle>Curriculum</CardTitle><GraduationCap className="size-4 text-accent" aria-hidden /></CardHeader>
            <CardContent className="p-0">
              {LESSONS.map((lesson) => (
                <button key={lesson.id} type="button" onClick={() => setActiveId(lesson.id)} className={`flex w-full items-center gap-2 border-b border-line px-3 py-2 text-left last:border-0 ${active.id === lesson.id ? "bg-accent-soft text-ink" : "text-muted hover:bg-panel"}`} aria-pressed={active.id === lesson.id}>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate text-[11px]">{lesson.title}</span>
                    <span className="block text-[9px] text-faint">{lesson.level}</span>
                  </span>
                  {selected[lesson.id] !== undefined ? (selected[lesson.id] === lesson.check.answer ? <CheckCircle2 className="size-3.5 shrink-0 text-positive" aria-label="answered correctly" /> : <XCircle className="size-3.5 shrink-0 text-negative" aria-label="answered incorrectly" />) : null}
                </button>
              ))}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><CardTitle>Return calculator</CardTitle><BookOpen className="size-4 text-accent" aria-hidden /></CardHeader>
            <CardContent className="space-y-2">
              <div className="grid grid-cols-2 gap-2">
                <Field label="Start price" htmlFor="ac-start"><Input id="ac-start" type="number" min={0.01} step={1} value={startPrice} onChange={(e) => setStartPrice(Number(e.target.value))} /></Field>
                <Field label="End price" htmlFor="ac-end"><Input id="ac-end" type="number" min={0.01} step={1} value={endPrice} onChange={(e) => setEndPrice(Number(e.target.value))} /></Field>
              </div>
              <Field label="Years" htmlFor="ac-years"><Input id="ac-years" type="number" min={0.08} step={0.5} value={years} onChange={(e) => setYears(Number(e.target.value))} /></Field>
              <dl className="divide-y divide-line border border-line text-[10px]">
                {[
                  ["Simple return", pct(simple)],
                  ["Log return", ratio(logReturn, 5)],
                  ["CAGR", pct(cagr)],
                  ["Terminal multiple", ratio(1 + simple, 4)],
                ].map(([label, value]) => (
                  <div key={label} className="flex justify-between px-2 py-1.5"><dt className="text-faint">{label}</dt><dd className="tnum text-ink">{value}</dd></div>
                ))}
              </dl>
            </CardContent>
          </Card>
        </div>

        <div className="min-w-0 space-y-4">
          <Card>
            <CardHeader>
              <div>
                <div className="label-caps text-accent">{active.level}</div>
                <CardTitle className="mt-1 text-base">{active.title}</CardTitle>
                <p className="mt-1 text-[11px] text-muted">{active.summary}</p>
              </div>
              <Badge variant="outline">lesson</Badge>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="border border-line bg-input px-4 py-3 font-mono text-[12px] leading-relaxed text-muted">{active.formula}</div>
              <div className="grid gap-3 md:grid-cols-2">
                <div>
                  <div className="label-caps mb-1.5">Variables</div>
                  <ul className="space-y-1 text-[10px] leading-relaxed text-muted">{active.variables.map((variable) => <li key={variable}>{variable}</li>)}</ul>
                </div>
                <div>
                  <div className="label-caps mb-1.5">Worked example</div>
                  <ul className="space-y-1.5 text-[10px] leading-relaxed text-muted">{active.worked.map((item) => <li key={item} className="flex gap-1.5"><span className="mt-[5px] size-1 shrink-0 bg-accent" aria-hidden />{item}</li>)}</ul>
                </div>
              </div>
              <div className="space-y-2 border-t border-line pt-3">
                {active.body.map((paragraph) => <p key={paragraph} className="text-[11px] leading-relaxed text-muted">{paragraph}</p>)}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader><div><CardTitle>Knowledge check</CardTitle><p className="mt-1 text-[10px] text-muted">{active.check.question}</p></div><Badge variant="accent">feedback included</Badge></CardHeader>
            <CardContent className="space-y-1.5">
              {active.check.options.map((option, index) => {
                const chosen = selected[active.id];
                const isChosen = chosen === index;
                const isAnswer = index === active.check.answer;
                const show = chosen !== undefined;
                return (
                  <button key={option} type="button" onClick={() => setSelected((current) => ({ ...current, [active.id]: index }))} className={`flex w-full items-center gap-2 border px-2.5 py-2 text-left text-[11px] ${show && isAnswer ? "border-positive/60 bg-positive/5 text-ink" : show && isChosen ? "border-negative/60 bg-negative/5 text-ink" : "border-line text-muted hover:border-line-strong"}`}>
                    <span className="grid size-4 shrink-0 place-items-center border border-line text-[9px]">{String.fromCharCode(65 + index)}</span>
                    <span className="flex-1">{option}</span>
                    {show && isAnswer ? <CheckCircle2 className="size-3.5 text-positive" aria-label="correct answer" /> : null}
                    {show && isChosen && !isAnswer ? <XCircle className="size-3.5 text-negative" aria-label="incorrect answer" /> : null}
                  </button>
                );
              })}
              {selected[active.id] !== undefined ? <p className="border-t border-line pt-2 text-[10px] leading-relaxed text-muted">{active.check.explanation}</p> : null}
            </CardContent>
          </Card>

          <Card>
            <CardHeader><div><CardTitle>Terminology</CardTitle><p className="mt-1 text-[10px] text-muted">{GLOSSARY.length} definitions used throughout the terminal.</p></div><Badge variant="outline">glossary</Badge></CardHeader>
            <CardContent>
              <Input value={glossaryQuery} onChange={(event) => setGlossaryQuery(event.target.value)} placeholder="Filter terms…" aria-label="Filter academy glossary" />
              <div className="mt-3 grid gap-px border border-line bg-line sm:grid-cols-2">
                {entries.map((entry) => (
                  <div key={entry.term} className="bg-surface p-2.5">
                    <div className="text-[11px] text-ink">{entry.term}</div>
                    <div className="text-[9px] text-accent">{entry.short}</div>
                    <p className="mt-1 text-[9px] leading-relaxed text-muted">{entry.detail}</p>
                  </div>
                ))}
              </div>
              {!entries.length ? <p className="mt-3 text-center text-[10px] text-faint">No matching term.</p> : null}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
