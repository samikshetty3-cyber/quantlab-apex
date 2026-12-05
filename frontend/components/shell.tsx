"use client";

import {
  Activity,
  BookOpen,
  BrainCircuit,
  ChevronLeft,
  ChevronRight,
  Code2,
  Command,
  Database,
  Dices,
  FlaskConical,
  GraduationCap,
  Landmark,
  LayoutDashboard,
  LineChart,
  Menu,
  Network,
  PieChart,
  ScanSearch,
  Search,
  ShieldAlert,
  Sigma,
  Sparkles,
  Workflow,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ComponentType } from "react";

import { CommandPalette, type PaletteItem } from "@/components/command-palette";
import { GlossaryDrawer } from "@/components/glossary-drawer";
import { ThemeToggle } from "@/components/theme-toggle";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useApi } from "@/lib/use-api";
import { cn } from "@/lib/utils";

type NavItem = {
  href: string;
  label: string;
  icon: ComponentType<{ className?: string; "aria-hidden"?: boolean }>;
  index?: string;
};

const RESEARCH_NAV: NavItem[] = [
  { href: "/market", label: "Market", icon: LayoutDashboard, index: "01" },
  { href: "/data", label: "Data Explorer", icon: Database, index: "02" },
  { href: "/backtest", label: "Backtesting", icon: LineChart, index: "03" },
  { href: "/strategy-lab", label: "Strategy Lab", icon: FlaskConical, index: "04" },
  { href: "/volatility", label: "Volatility Lab", icon: Activity, index: "05" },
  { href: "/risk", label: "Risk Engine", icon: ShieldAlert, index: "06" },
  { href: "/monte-carlo", label: "Monte Carlo", icon: Dices, index: "07" },
  { href: "/derivatives", label: "Derivatives", icon: Sigma, index: "08" },
  { href: "/portfolio", label: "Portfolio Lab", icon: PieChart, index: "09" },
  { href: "/factors", label: "Factor Research", icon: Sigma, index: "10" },
  { href: "/ml", label: "ML Lab", icon: BrainCircuit, index: "11" },
];

const PLATFORM_NAV: NavItem[] = [
  { href: "/long-run", label: "Long-Run Data", icon: Landmark },
  { href: "/macro", label: "Macro Intelligence", icon: Landmark },
  { href: "/systemic-risk", label: "Systemic Risk Lab", icon: Network },
  { href: "/strategy-builder", label: "Strategy Builder", icon: Workflow },
  { href: "/diagnostics", label: "Research Diagnostics", icon: ScanSearch },
  { href: "/research", label: "Research Studio", icon: FlaskConical },
  { href: "/academy", label: "Quant Academy", icon: GraduationCap },
  { href: "/developers", label: "Developer Platform", icon: Code2 },
  { href: "/methodology", label: "Methodology", icon: BookOpen },
  { href: "/showcase", label: "Product Tour", icon: Sparkles },
];

const ALL_NAV = [...RESEARCH_NAV, ...PLATFORM_NAV];

function optionGroup(href: string): string {
  return RESEARCH_NAV.some((item) => item.href === href) ? "Research modules" : "Platform";
}

const PALETTE_ITEMS: PaletteItem[] = [
  ...ALL_NAV.map((item) => ({
    href: item.href,
    label: item.label,
    group: optionGroup(item.href),
    keywords: item.index ? `module ${item.index}` : "",
  })),
  { href: "/", label: "Product overview", group: "QuantLab", keywords: "landing home about" },
];

function NavLink({
  item,
  active,
  collapsed,
  onNavigate,
}: {
  item: NavItem;
  active: boolean;
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const Icon = item.icon;
  return (
    <Link
      href={item.href}
      onClick={onNavigate}
      title={collapsed ? item.label : undefined}
      className={cn(
        "group relative flex h-8 items-center gap-2.5 border-l-2 border-transparent px-3 text-[11px] transition-colors",
        active ? "border-accent bg-accent-soft text-ink" : "text-muted hover:bg-panel hover:text-ink",
        collapsed && "justify-center px-0",
      )}
      aria-current={active ? "page" : undefined}
    >
      <Icon className={cn("size-[15px] shrink-0", active ? "text-accent" : "text-faint group-hover:text-muted")} aria-hidden />
      {!collapsed ? (
        <>
          <span className="truncate">{item.label}</span>
          <span className="ml-auto flex items-center gap-1">
            {item.index ? <span className="font-mono text-[9px] text-faint">{item.index}</span> : null}
          </span>
        </>
      ) : null}
    </Link>
  );
}

function SidebarContent({
  collapsed,
  pathname,
  onNavigate,
}: {
  collapsed: boolean;
  pathname: string;
  onNavigate?: () => void;
}) {
  return (
    <div className="flex h-full flex-col">
      <div className={cn("flex h-14 shrink-0 items-center gap-2.5 border-b border-line px-3", collapsed && "justify-center px-0")}>
        <Link
          href="/"
          aria-label="QuantLab product overview"
          className="grid size-8 shrink-0 place-items-center border border-accent/50 bg-panel font-mono text-[13px] font-bold text-accent"
        >
          Q
        </Link>
        {!collapsed ? (
          <div className="min-w-0">
            <div className="text-[12px] font-semibold tracking-[0.08em] text-ink">QUANTLAB</div>
            <div className="text-[8px] uppercase tracking-[0.18em] text-faint">Quantitative Research</div>
          </div>
        ) : null}
      </div>

      <nav className="flex-1 overflow-y-auto py-3" aria-label="Primary navigation">
        {!collapsed ? <div className="label-caps px-3 pb-1.5">Research</div> : null}
        <div className="space-y-0.5">
          {RESEARCH_NAV.map((item) => (
            <NavLink key={item.href} item={item} active={pathname === item.href} collapsed={collapsed} onNavigate={onNavigate} />
          ))}
        </div>
        {!collapsed ? <div className="label-caps px-3 pb-1.5 pt-4">Platform</div> : <div className="mx-2 my-2 border-t border-line" />}
        <div className="space-y-0.5">
          {PLATFORM_NAV.map((item) => (
            <NavLink key={item.href} item={item} active={pathname === item.href} collapsed={collapsed} onNavigate={onNavigate} />
          ))}
        </div>
      </nav>

      <div className="shrink-0 border-t border-line p-2.5">
        {!collapsed ? (
          <>
            <div className="flex items-center gap-1.5 text-[9px] text-faint">
              <span className="size-1.5 rounded-full bg-warning" aria-hidden />
              Synthetic demo + public data
            </div>
            <div className="mt-1 text-[9px] text-faint">QuantLab v0.2.0 · Apache-2.0</div>
            <div className="mt-1 text-[9px] text-faint">Research use only · not advice</div>
          </>
        ) : (
          <div className="grid place-items-center py-1" title="Synthetic demo + public macro data">
            <span className="size-1.5 rounded-full bg-warning" aria-hidden />
          </div>
        )}
      </div>
    </div>
  );
}

function HealthStatus() {
  const { data, error } = useApi<{ status: string; version?: string }>("/v1/health");
  const online = data?.status === "ok";
  const offline = Boolean(error);
  return (
    <span
      className="hidden items-center gap-1.5 text-[10px] text-faint sm:inline-flex"
      title={offline ? error ?? "API offline" : `FastAPI backend${data?.version ? ` v${data.version}` : ""}`}
    >
      <span className={cn("size-1.5 rounded-full", online ? "bg-positive" : offline ? "bg-negative" : "bg-faint")} aria-hidden />
      {online ? "API online" : offline ? "API offline" : "Connecting"}
    </span>
  );
}

export function Shell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [glossaryOpen, setGlossaryOpen] = useState(false);

  useEffect(() => {
    const stored = window.localStorage.getItem("quantlab.sidebar.collapsed");
    if (stored === "1") setCollapsed(true);
  }, []);

  useEffect(() => {
    setMobileOpen(false);
    setPaletteOpen(false);
    setGlossaryOpen(false);
  }, [pathname]);

  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen((current) => !current);
      }
    };
    window.addEventListener("keydown", handler);
    return () => window.removeEventListener("keydown", handler);
  }, []);

  const toggleCollapsed = () => {
    setCollapsed((current) => {
      window.localStorage.setItem("quantlab.sidebar.collapsed", current ? "0" : "1");
      return !current;
    });
  };

  const activeItem = ALL_NAV.find((item) => item.href === pathname);

  if (pathname === "/") {
    return <>{children}</>;
  }

  return (
    <div className="flex min-h-screen bg-bg">
      <a href="#main-content" className="skip-link">Skip to main content</a>
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-line bg-panel transition-[width] duration-150 lg:flex",
          collapsed ? "w-[64px]" : "w-[228px]",
        )}
        aria-label="Primary navigation"
      >
        <SidebarContent collapsed={collapsed} pathname={pathname} />
        <button
          type="button"
          onClick={toggleCollapsed}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="focus-ring absolute -right-3 top-[62px] grid size-6 place-items-center rounded-full border border-line-strong bg-elevated text-faint hover:text-ink"
        >
          {collapsed ? <ChevronRight className="size-3.5" /> : <ChevronLeft className="size-3.5" />}
        </button>
      </aside>

      {mobileOpen ? (
        <div className="fixed inset-0 z-50 lg:hidden">
          <button type="button" aria-label="Close navigation" className="absolute inset-0 bg-black/70" onClick={() => setMobileOpen(false)} />
          <div className="absolute inset-y-0 left-0 w-[248px] border-r border-line bg-panel">
            <button
              type="button"
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="focus-ring absolute right-2 top-4 z-10 grid size-7 place-items-center text-muted hover:text-ink"
            >
              <X className="size-4" />
            </button>
            <SidebarContent collapsed={false} pathname={pathname} onNavigate={() => setMobileOpen(false)} />
          </div>
        </div>
      ) : null}

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-30 flex h-12 shrink-0 items-center gap-2 border-b border-line bg-surface/95 px-3 backdrop-blur-sm sm:px-5">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMobileOpen(true)} aria-label="Open navigation">
            <Menu />
          </Button>
          <div className="hidden min-w-0 items-center gap-2 text-[10px] uppercase tracking-[0.14em] text-faint xl:flex">
            <span>QuantLab</span>
            <span aria-hidden>/</span>
            <span className="truncate text-muted">{activeItem?.label ?? "Terminal"}</span>
          </div>

          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="focus-ring ml-0 flex h-7 w-7 items-center justify-center border border-line text-faint hover:border-line-strong hover:text-ink sm:ml-2 sm:w-[220px] sm:justify-start sm:gap-2 sm:px-2"
            aria-label="Open global search and command palette"
          >
            <Search className="size-3" aria-hidden />
            <span className="hidden text-[10px] sm:inline">Search or jump to…</span>
            <kbd className="ml-auto hidden border border-line px-1 font-mono text-[8px] sm:inline">⌘K</kbd>
          </button>

          <div className="ml-auto flex items-center gap-2">
            <HealthStatus />
            <span className="hidden items-center gap-1 border border-line-strong bg-panel px-1.5 py-1 text-[9px] uppercase tracking-wide text-warning md:inline-flex">
              <span className="size-1.5 rounded-full bg-warning" aria-hidden />
              Demo data synthetic
            </span>
            <button
              type="button"
              onClick={() => setGlossaryOpen(true)}
              className="focus-ring hidden items-center gap-1 border border-line px-1.5 py-1 text-[9px] text-muted hover:text-ink sm:inline-flex"
              aria-label="Open quantitative glossary"
            >
              <BookOpen className="size-3" aria-hidden /> Glossary
            </button>
            <ThemeToggle />
            <Link href="/methodology" className="focus-ring hidden items-center text-[10px] text-muted hover:text-ink xl:flex">
              Methodology
            </Link>
          </div>
        </header>

        <main id="main-content" className="mx-auto w-full max-w-[1560px] flex-1 px-4 py-5 sm:px-6">{children}</main>

        <footer className="border-t border-line px-4 py-3 sm:px-6">
          <div className="mx-auto flex max-w-[1560px] flex-col gap-1.5 text-[10px] leading-relaxed text-faint md:flex-row md:items-center md:justify-between">
            <p className="max-w-4xl">
              QuantLab is an open-source research and education platform. It does not provide personalized investment
              advice, brokerage services, or live trading. Bundled market data is synthetic; macro data is a public U.S.
              snapshot. Backtests are subject to look-ahead, survivorship, transaction-cost, and model risk.
            </p>
            <div className="flex shrink-0 items-center gap-2">
              <Sparkles className="size-3 text-warning" aria-hidden />
              <span>Open source · Apache-2.0 · v0.2.0</span>
            </div>
          </div>
        </footer>
      </div>

      <CommandPalette open={paletteOpen} onClose={() => setPaletteOpen(false)} items={PALETTE_ITEMS} />
      <GlossaryDrawer open={glossaryOpen} onClose={() => setGlossaryOpen(false)} />
    </div>
  );
}
