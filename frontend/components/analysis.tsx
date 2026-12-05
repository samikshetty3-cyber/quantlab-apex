import { AlertTriangle, Database, Info, RefreshCw } from "lucide-react";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { glossaryEntry } from "@/lib/glossary";
import { cn } from "@/lib/utils";

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
}: {
  eyebrow: string;
  title: string;
  description: string;
  actions?: ReactNode;
}) {
  return (
    <div className="mb-4 flex flex-col gap-3 border-b border-line pb-4 md:flex-row md:items-end md:justify-between">
      <div className="min-w-0">
        <div className="label-caps mb-1.5 text-accent/80">{eyebrow}</div>
        <h1 className="text-xl font-semibold tracking-tight text-ink md:text-[22px]">{title}</h1>
        <p className="mt-1 max-w-3xl text-[11px] leading-relaxed text-muted">{description}</p>
      </div>
      {actions ? <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export function Metric({
  label,
  value,
  sub,
  tone = "neutral",
  className,
}: {
  label: string;
  value: ReactNode;
  sub?: ReactNode;
  tone?: "neutral" | "positive" | "negative" | "accent";
  className?: string;
}) {
  const toneClass =
    tone === "positive" ? "text-positive" : tone === "negative" ? "text-negative" : tone === "accent" ? "text-accent" : "text-ink";
  const entry = glossaryEntry(label);
  return (
    <div className={cn("min-w-0 border-l border-line px-3 py-2 first:border-l-0 first:pl-0", className)}>
      <div className="label-caps flex items-center gap-1 truncate" title={entry ? `${entry.term}: ${entry.detail}` : undefined}>
        <span className="truncate">{label}</span>
        {entry ? <Info className="size-2.5 shrink-0 text-faint" aria-hidden /> : null}
      </div>
      <div className={cn("tnum mt-1 truncate text-[17px] font-medium leading-tight", toneClass)}>{value}</div>
      {sub ? <div className="mt-0.5 truncate text-[10px] text-faint">{sub}</div> : null}
    </div>
  );
}

export function MetricStrip({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <div className={cn("grid grid-cols-2 gap-y-3 rounded-md border border-line bg-surface px-4 py-3 sm:grid-cols-3 xl:grid-cols-6", className)}>
      {children}
    </div>
  );
}

export function LoadingBlock({ label = "Computing analytics…" }: { label?: string }) {
  return (
    <div className="rounded-md border border-line bg-surface p-4" role="status" aria-live="polite">
      <div className="mb-4 flex items-center gap-2 text-[11px] text-muted">
        <span className="size-1.5 animate-pulse rounded-full bg-accent" aria-hidden />
        {label}
      </div>
      <div className="space-y-2" aria-hidden>
        <div className="skeleton h-3 w-1/3" />
        <div className="skeleton h-24 w-full" />
        <div className="grid grid-cols-3 gap-2">
          <div className="skeleton h-12" />
          <div className="skeleton h-12" />
          <div className="skeleton h-12" />
        </div>
      </div>
    </div>
  );
}

export function ErrorBlock({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="flex items-start gap-3 rounded-md border border-negative/40 bg-negative/10 px-4 py-3">
      <AlertTriangle className="mt-0.5 size-4 shrink-0 text-negative" aria-hidden />
      <div className="min-w-0 flex-1">
        <div className="text-xs font-medium text-negative">Calculation could not be completed</div>
        <p className="mt-1 break-words text-[11px] leading-relaxed text-muted">{message}</p>
      </div>
      {onRetry ? (
        <Button variant="outline" size="sm" onClick={onRetry}>
          <RefreshCw /> Retry
        </Button>
      ) : null}
    </div>
  );
}

export function EmptyBlock({ message }: { message: string }) {
  return (
    <div className="rounded-md border border-dashed border-line bg-surface px-4 py-12 text-center text-xs text-faint">
      {message}
    </div>
  );
}

export function AsyncBlock({
  loading,
  error,
  hasData,
  onRetry,
  children,
  label,
}: {
  loading: boolean;
  error: string | null;
  hasData: boolean;
  onRetry?: () => void;
  children: ReactNode;
  label?: string;
}) {
  if (error) return <ErrorBlock message={error} onRetry={onRetry} />;
  if (loading && !hasData) return <LoadingBlock label={label} />;
  if (!hasData) return <EmptyBlock message="Run the analysis to populate results." />;
  return <>{children}</>;
}

export function DataProvenance({
  notice,
  dataset,
}: {
  notice: { label: string; is_synthetic: boolean; source: string; license: string; disclaimer: string };
  dataset?: { ticker: string; start: string; end: string; observations: number; is_synthetic?: boolean };
}) {
  return (
    <div className="flex items-start gap-2 border-t border-line px-4 py-2.5 text-[10px] leading-relaxed text-faint">
      <Database className="mt-0.5 size-3.5 shrink-0 text-faint" aria-hidden />
      <div>
        <span className="text-muted">{notice.label}</span>
        {dataset ? (
          <span>
            {" "}
            · {dataset.ticker} · {dataset.start} → {dataset.end} · {dataset.observations.toLocaleString()} observations
          </span>
        ) : null}
        {" · "}
        {notice.source}
        {" · "}
        {notice.license}
        {notice.is_synthetic ? (
          <Badge variant="warning" className="ml-1.5 align-middle">
            synthetic
          </Badge>
        ) : null}
        <div className="mt-0.5">{notice.disclaimer}</div>
      </div>
    </div>
  );
}

export function NoteList({ title = "Methodology & limitations", notes }: { title?: string; notes: string[] }) {
  return (
    <div>
      <div className="label-caps mb-1.5">{title}</div>
      <ul className="space-y-1.5">
        {notes.map((note) => (
          <li key={note} className="flex gap-2 text-[11px] leading-relaxed text-muted">
            <span className="mt-[6px] size-1 shrink-0 bg-faint" aria-hidden />
            <span>{note}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function SectionTitle({ children, right }: { children: ReactNode; right?: ReactNode }) {
  return (
    <div className="mb-2 flex items-center justify-between gap-2">
      <h2 className="text-[12px] font-medium text-ink">{children}</h2>
      {right}
    </div>
  );
}
