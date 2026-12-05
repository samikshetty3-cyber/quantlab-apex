import { ArrowRight, CheckCircle2, CircleSlash, FileText, Github, Landmark, LineChart, ShieldCheck } from "lucide-react";
import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

const STATS = [
  { value: "23", label: "application routes", note: "audited in a real browser" },
  { value: "254", label: "backend tests collected", note: "245 passed; 9 optional-data skips" },
  { value: "1,845", label: "months of real data", note: "U.S. equities, 1871–2024" },
  { value: "0", label: "browser console errors", note: "desktop, tablet, phone" },
];

const MODULES = [
  {
    title: "Research engine",
    href: "/backtest",
    copy: "Backtests, walk-forward selection with purge/embargo, block bootstrap, deflated Sharpe, sensitivity heatmaps, and multi-asset accounting with costs.",
    icon: LineChart,
  },
  {
    title: "Risk and portfolio",
    href: "/risk",
    copy: "VaR/CVaR, stress episodes, rolling correlation, Ledoit-Wolf shrinkage, risk parity, max diversification, and out-of-sample evaluation.",
    icon: ShieldCheck,
  },
  {
    title: "Real long-run evidence",
    href: "/long-run",
    copy: "150 years of monthly real total returns with bootstrap intervals, variance ratios, structural-break diagnostics, and explicit limitations.",
    icon: Landmark,
  },
  {
    title: "Systemic risk laboratory",
    href: "/systemic-risk",
    copy: "Hypothetical financial networks with Eisenberg–Noe clearing, threshold contagion, centrality, concentration, and topology comparison.",
    icon: Landmark,
  },
  {
    title: "Research diagnostics",
    href: "/diagnostics",
    copy: "Fifteen deterministic checks for leakage timing, costs, multiple testing, stationarity, dependence, and holdout separation — with what each cannot establish.",
    icon: ShieldCheck,
  },
];


export default function ShowcasePage() {
  return (
    <div className="mx-auto max-w-[1180px]">
      <section className="border-b border-line pb-8 pt-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge variant="accent">open source · Apache-2.0</Badge>
          <Badge variant="outline">local-first</Badge>
          <Badge variant="outline">real vs synthetic labeled</Badge>
        </div>
        <h1 className="mt-4 max-w-3xl text-balance text-3xl font-semibold leading-tight text-ink sm:text-4xl">
          Quantitative research you can audit, not just admire.
        </h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted">
          QuantLab is a working research terminal: backtesting, volatility, risk, portfolio construction,
          factor models, Monte Carlo, machine learning, and a reproducible long-run study of U.S. equity
          volatility. Analytical results are computed by the engine; this tour also includes historical audit summaries.
        </p>
        <div className="mt-5 flex flex-wrap gap-2">
          <Button asChild>
            <Link href="/market">
              Open the terminal <ArrowRight />
            </Link>
          </Button>
          <Button variant="secondary" asChild>
            <Link href="/long-run">See the long-run study</Link>
          </Button>
          <Button variant="ghost" asChild>
            <Link href="/developers">API and SDK</Link>
          </Button>
        </div>
      </section>

      <section className="grid grid-cols-2 gap-3 border-b border-line py-6 lg:grid-cols-4">
        {STATS.map((stat) => (
          <div key={stat.label}>
            <div className="text-2xl font-semibold text-ink">{stat.value}</div>
            <div className="text-[11px] text-muted">{stat.label}</div>
            <div className="mt-0.5 text-[10px] text-faint">{stat.note}</div>
          </div>
        ))}
      </section>

      <section className="grid grid-cols-1 gap-4 py-8 md:grid-cols-3">
        {MODULES.map((module) => {
          const Icon = module.icon;
          return (
            <Card key={module.title}>
              <CardHeader>
                <div>
                  <CardTitle>{module.title}</CardTitle>
                  <CardDescription className="mt-1">{module.copy}</CardDescription>
                </div>
                <Icon className="size-4 text-accent" aria-hidden />
              </CardHeader>
              <CardContent>
                <Link href={module.href} className="inline-flex items-center gap-1 text-[11px] text-accent hover:underline">
                  Explore module <ArrowRight className="size-3" aria-hidden />
                </Link>
              </CardContent>
            </Card>
          );
        })}
      </section>

      <section className="grid grid-cols-1 gap-4 border-t border-line py-8 lg:grid-cols-[1.1fr_1fr]">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>Optional historical research</CardTitle><CardDescription>Obtain licensed data locally and reproduce the study. Historical outputs are not bundled.</CardDescription></div></CardHeader><CardContent><Link href="/long-run">Open local study</Link></CardContent></Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>How the claims are checked</CardTitle>
              <CardDescription>
                The release candidate is defined by executable evidence, not a feature list.
              </CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
            {[
              "245 backend tests passed in release-preparation CI, including hand-solved network clearing, closed-form pricing, and a workflow engine checked against the independent backtest path.",
              "A Playwright audit loads all 23 routes at desktop width and representative pages at phone and tablet widths, failing on console errors or overflow.",
              "Historical study scripts can regenerate results locally; restricted outputs are not bundled.",
              "pip-audit and npm audit are part of the release checklist; known findings are fixed, not waived.",
            ].map((item) => (
              <div key={item} className="flex gap-2">
                <CheckCircle2 className="mt-0.5 size-3.5 shrink-0 text-positive" aria-hidden />
                <span>{item}</span>
              </div>
            ))}
            <div className="flex gap-2 border-t border-line pt-2 text-faint">
              <FileText className="mt-0.5 size-3.5 shrink-0" aria-hidden />
              <span>
                Read the <Link href="/methodology" className="text-accent hover:underline">methodology</Link>, or the
                repository&apos;s <span className="font-mono">docs/BROWSER_AUDIT.md</span> and{" "}
                <span className="font-mono">docs/AUDIT.md</span>.
              </span>
            </div>
          </CardContent>
        </Card>
      </section>

      <section className="border-t border-line py-8"><h2 className="text-lg font-semibold">Try the synthetic demonstration</h2><Link href="/demo">Open restricted demo</Link><p>Fresh screenshots will be captured from the sanitized build.</p></section>

      <section className="grid grid-cols-1 gap-4 border-t border-line py-8 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <div>
              <CardTitle>What this is not</CardTitle>
              <CardDescription>Stated plainly, because overclaiming is the failure mode that matters here.</CardDescription>
            </div>
            <CircleSlash className="size-4 text-warning" aria-hidden />
          </CardHeader>
          <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
            <p>
              The bundled <span className="font-mono">QLX-*</span> tickers are a deterministic synthetic universe,
              not real securities. Only the long-run series and the macro snapshot use public data, and both are
              fixed, revision-prone snapshots rather than live feeds.
            </p>
            <p>
              Nothing here is investment advice, a broker connection, or evidence of live performance. Backtests
              carry look-ahead, survivorship, transaction-cost, and model risk; the interface says so next to the
              results.
            </p>
            <p className="border-t border-line pt-2 text-faint">
              Development was AI-assisted and independently reviewed by rerunning the tests, the browser audit, and
              the research script. No users, downloads, endorsements, or adoption metrics are claimed.
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div>
              <CardTitle>Take it for a spin</CardTitle>
              <CardDescription>Run it locally in about a minute; no account, API key, or paid service.</CardDescription>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 text-[11px] leading-relaxed text-muted">
            <pre className="overflow-x-auto rounded-sm border border-line bg-panel p-3 text-[10px] leading-relaxed text-ink">
{`python -m venv .venv && . .venv/bin/activate
pip install -r backend/requirements.txt
cd backend && uvicorn app.main:app --port 8000

cd frontend && npm install && npm run dev`}
            </pre>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" asChild>
                <Link href="/developers">
                  <Github /> SDK and API
                </Link>
              </Button>
              <Button variant="ghost" size="sm" asChild>
                <Link href="/academy">Learn the maths</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
