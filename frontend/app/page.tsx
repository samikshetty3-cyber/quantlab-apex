import {
  Activity,
  ArrowRight,
  BrainCircuit,
  Database,
  Dices,
  FlaskConical,
  Landmark,
  LineChart,
  PieChart,
  ShieldAlert,
  Sigma,
} from "lucide-react";
import Link from "next/link";

const MODULES = [
  { href: "/market", icon: LineChart, title: "Market & Data", copy: "Provenance, quality reports, fingerprints, uploads, and exploratory charts." },
  { href: "/strategy-lab", icon: FlaskConical, title: "Strategy Lab", copy: "Walk-forward selection, embargoes, bootstrap intervals, deflated Sharpe, multi-asset accounting." },
  { href: "/volatility", icon: Activity, title: "Volatility", copy: "EWMA, Parkinson, Garman-Klass, GARCH-family comparison, autocorrelation, forecast scoring." },
  { href: "/risk", icon: ShieldAlert, title: "Risk", copy: "Historical and parametric tails, stress episodes, shock scenarios, rolling correlation." },
  { href: "/monte-carlo", icon: Dices, title: "Stochastic Lab", copy: "Historical and block bootstrap, correlated paths, drawdown distributions, convergence." },
  { href: "/portfolio", icon: PieChart, title: "Portfolio", copy: "Shrinkage, risk parity, max diversification, weight caps, clustering, out-of-sample checks." },
  { href: "/factors", icon: Sigma, title: "Factors", copy: "Five-factor and momentum models, rolling exposures, diagnostics, chronological model comparison." },
  { href: "/ml", icon: BrainCircuit, title: "ML Lab", copy: "Purged chronological splits, time-series CV, baselines, trees, permutation importance, model cards." },
  { href: "/macro", icon: Landmark, title: "Macro", copy: "A sourced U.S. public snapshot with revision caveats, yield curve, and recession overlays." },
  { href: "/data", icon: Database, title: "Data Explorer", copy: "Inspect coverage, gaps, descriptives, and export the exact series behind every result." },
];

const PROOF = [
  ["Look-ahead controls", "Signals lag one bar, factor sorts use prior information, and tests assert the timing."],
  ["Out-of-sample", "Rolling walk-forward with embargoes, purged ML splits, and CV-based model selection."],
  ["Uncertainty", "Seeded block bootstrap intervals and selection-adjusted Sharpe diagnostics."],
  ["Provenance", "Synthetic series are labeled; macro carries provider, retrieval time, units, and revisions caveats."],
  ["Reproducibility", "Configurations, dataset fingerprints, artifact hashes, package versions, and manifests."],
  ["Honest limits", "No live trading, no personalized advice, and no claim that a backtest predicts markets."],
];

export default function LandingPage() {
  return (
    <div className="min-h-screen bg-bg">
      <header className="sticky top-0 z-30 border-b border-line bg-bg/95 backdrop-blur">
        <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4 sm:px-6">
          <Link href="/" className="flex items-center gap-2.5" aria-label="QuantLab home">
            <span className="grid size-7 place-items-center border border-accent/50 bg-panel font-mono text-[12px] font-bold text-accent">Q</span>
            <span>
              <span className="block text-[12px] font-semibold tracking-[0.1em] text-ink">QUANTLAB</span>
              <span className="block text-[8px] uppercase tracking-[0.2em] text-faint">Quantitative research</span>
            </span>
          </Link>
          <nav className="flex items-center gap-4 text-[11px] text-muted" aria-label="Product">
            <a href="#modules" className="hidden hover:text-ink sm:inline">Modules</a>
            <a href="#rigor" className="hidden hover:text-ink md:inline">Method</a>
            <Link href="/methodology" className="hidden hover:text-ink sm:inline">Documentation</Link>
            <Link href="/market" className="inline-flex items-center gap-1 border border-accent bg-accent px-3 py-1.5 text-[11px] font-medium text-[#04161a] hover:bg-accent/90">
              Open terminal <ArrowRight className="size-3" aria-hidden />
            </Link>
          </nav>
        </div>
      </header>

      <main>
        <section className="hairline-grid border-b border-line">
          <div className="mx-auto grid max-w-6xl gap-10 px-4 py-16 sm:px-6 lg:grid-cols-[1.25fr_0.75fr] lg:py-24">
            <div>
              <div className="label-caps mb-4 text-accent">Open source · Apache-2.0 · Research only</div>
              <h1 className="max-w-3xl text-4xl font-semibold leading-[1.08] tracking-tight text-ink md:text-6xl">
                Quantitative research without the black box.
              </h1>
              <p className="mt-5 max-w-2xl text-sm leading-relaxed text-muted md:text-base">
                QuantLab is a working research terminal for backtesting, volatility, risk, portfolio construction,
                factor models, stochastic simulation, machine learning, and macroeconomics. Every number is computed
                from inspectable data, with its assumptions and failure modes attached.
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-3">
                <Link href="/market" className="inline-flex h-10 items-center gap-2 bg-accent px-5 text-xs font-semibold text-[#04161a] hover:bg-accent/90">
                  Explore the terminal <ArrowRight className="size-3.5" aria-hidden />
                </Link>
                <Link href="/academy" className="inline-flex h-10 items-center gap-2 border border-line-strong px-5 text-xs text-ink hover:bg-panel">
                  Learn the mathematics
                </Link>
                <Link href="/research" className="inline-flex h-10 items-center gap-2 px-3 text-xs text-muted hover:text-ink">
                  Reproducible studies
                </Link>
              </div>
              <p className="mt-6 max-w-2xl border-l border-warning/60 pl-3 text-[10px] leading-relaxed text-faint">
                Bundled equities are a deterministic synthetic dataset, clearly labeled wherever shown. Macro uses a
                locally built public U.S. series snapshot. Nothing here is investment advice or a live trading system.
              </p>
            </div>

            <div className="self-end border border-line bg-surface">
              <div className="flex items-center justify-between border-b border-line px-3 py-2">
                <span className="label-caps">Evidence at a glance</span>
                <span className="font-mono text-[9px] text-positive">verified</span>
              </div>
              <dl className="divide-y divide-line">
                {[
                  ["5,217", "sessions per synthetic series, 2005–2024"],
                  ["10", "public U.S. macro series, 1990–2026"],
                  ["5", "factor specifications compared out of sample"],
                  ["4", "structured research methods with manifests"],
                  ["0", "paid data subscriptions or API keys required"],
                ].map(([value, label]) => (
                  <div key={label} className="flex items-baseline gap-4 px-4 py-3">
                    <dt className="tnum w-12 shrink-0 text-right text-[20px] font-medium text-accent">{value}</dt>
                    <dd className="text-[10px] leading-relaxed text-muted">{label}</dd>
                  </div>
                ))}
              </dl>
              <div className="border-t border-line px-4 py-2 text-[9px] text-faint">
                Counts are from the bundled snapshot and API metadata, not adoption claims.
              </div>
            </div>
          </div>
        </section>

        <section id="modules" className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <div className="flex flex-col gap-2 border-b border-line pb-5 md:flex-row md:items-end md:justify-between">
            <div>
              <div className="label-caps text-accent">Research surface</div>
              <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">One terminal, ten connected disciplines.</h2>
            </div>
            <p className="max-w-md text-[11px] leading-relaxed text-muted">
              Shared data provenance, typed API contracts, and documented conventions across every module. No decorative
              tickers, fake feeds, or placeholder charts.
            </p>
          </div>
          <div className="mt-4 grid grid-cols-1 gap-px border border-line bg-line sm:grid-cols-2 lg:grid-cols-5">
            {MODULES.map((module) => {
              const Icon = module.icon;
              return (
                <Link key={module.href} href={module.href} className="group bg-surface p-4 transition-colors hover:bg-panel">
                  <Icon className="size-4 text-accent" aria-hidden />
                  <h3 className="mt-3 text-[12px] font-medium text-ink">{module.title}</h3>
                  <p className="mt-1 text-[10px] leading-relaxed text-muted">{module.copy}</p>
                  <span className="mt-3 inline-flex items-center gap-1 text-[9px] text-faint group-hover:text-accent">
                    Open <ArrowRight className="size-2.5" aria-hidden />
                  </span>
                </Link>
              );
            })}
          </div>
        </section>

        <section id="rigor" className="border-y border-line bg-surface">
          <div className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
            <div className="grid gap-8 lg:grid-cols-[0.8fr_1.2fr]">
              <div>
                <div className="label-caps text-accent">Scientific posture</div>
                <h2 className="mt-1 text-2xl font-semibold tracking-tight text-ink">Rigor is visible, not implied.</h2>
                <p className="mt-3 text-[11px] leading-relaxed text-muted">
                  A result without its sample, method, and failure modes is marketing. QuantLab keeps formulas,
                  conventions, provenance, uncertainty, and limitations next to the output.
                </p>
                <Link href="/methodology" className="mt-5 inline-flex items-center gap-1 text-[11px] text-accent hover:underline">
                  Read the methodology <ArrowRight className="size-3" aria-hidden />
                </Link>
              </div>
              <div className="grid gap-px border border-line bg-line sm:grid-cols-2">
                {PROOF.map(([title, copy]) => (
                  <div key={title} className="bg-surface p-4">
                    <h3 className="text-[11px] font-medium text-ink">{title}</h3>
                    <p className="mt-1 text-[10px] leading-relaxed text-muted">{copy}</p>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-14 sm:px-6">
          <div className="grid gap-8 lg:grid-cols-2">
            <div className="border border-line bg-surface p-6">
              <div className="label-caps text-accent">What this is not</div>
              <h2 className="mt-1 text-xl font-semibold text-ink">No fabricated edge.</h2>
              <ul className="mt-4 space-y-2 text-[11px] leading-relaxed text-muted">
                <li>Not a broker, adviser, or signal service.</li>
                <li>No live order routing or real-money execution.</li>
                <li>No claim that in-sample performance persists.</li>
                <li>No proprietary data redistributed without permission.</li>
                <li>No AI-generated pseudo-data filling missing modules.</li>
              </ul>
            </div>
            <div className="border border-line bg-surface p-6">
              <div className="label-caps text-accent">Built for inspection</div>
              <h2 className="mt-1 text-xl font-semibold text-ink">Run it locally. Audit every layer.</h2>
              <p className="mt-3 text-[11px] leading-relaxed text-muted">
                The API, quant engine, frontend, SDK, CLI, tests, and reproducible studies live in one repository. Start
                the backend, start the frontend, and inspect the OpenAPI contract at <code className="text-ink">/docs</code>.
              </p>
              <div className="mt-4 border border-line bg-input px-3 py-2 font-mono text-[10px] text-muted">
                ./scripts/dev.sh
              </div>
              <div className="mt-4 flex flex-wrap gap-3 text-[10px] text-muted">
                <Link href="/developers" className="text-accent hover:underline">REST API & SDK</Link>
                <Link href="/academy" className="text-accent hover:underline">Quant Academy</Link>
                <Link href="/research" className="text-accent hover:underline">Research Studio</Link>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="border-t border-line px-4 py-6 sm:px-6">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 text-[10px] text-faint md:flex-row md:items-center md:justify-between">
          <p>QuantLab · Apache-2.0 · Research and education only. Not investment advice.</p>
          <div className="flex gap-4">
            <Link href="/methodology" className="hover:text-ink">Methodology</Link>
            <Link href="/developers" className="hover:text-ink">Developers</Link>
            <Link href="/market" className="hover:text-ink">Terminal</Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
