"use client";

import { Search, X } from "lucide-react";
import { useMemo, useState } from "react";

import { GLOSSARY } from "@/lib/glossary";

export function GlossaryDrawer({ open, onClose }: { open: boolean; onClose: () => void }) {
  const [query, setQuery] = useState("");
  const entries = useMemo(() => {
    const normalized = query.toLowerCase().trim();
    if (!normalized) return GLOSSARY;
    return GLOSSARY.filter(
      (entry) =>
        entry.term.toLowerCase().includes(normalized) ||
        entry.short.toLowerCase().includes(normalized) ||
        entry.detail.toLowerCase().includes(normalized),
    );
  }, [query]);

  if (!open) return null;
  return (
    <div className="fixed inset-0 z-[70]" role="presentation">
      <button type="button" className="absolute inset-0 bg-black/55" onClick={onClose} aria-label="Close glossary" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label="Quantitative glossary"
        className="absolute inset-y-0 right-0 flex w-[min(520px,100vw)] flex-col border-l border-line bg-surface shadow-2xl"
      >
        <div className="flex items-center justify-between border-b border-line px-4 py-3">
          <div>
            <div className="text-[13px] font-medium text-ink">Quantitative glossary</div>
            <div className="text-[10px] text-faint">Definitions used across every module</div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close glossary" className="focus-ring p-1 text-muted hover:text-ink">
            <X className="size-4" />
          </button>
        </div>
        <div className="flex items-center gap-2 border-b border-line px-4">
          <Search className="size-3.5 text-faint" aria-hidden />
          <input
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={`Filter ${GLOSSARY.length} terms…`}
            aria-label="Filter glossary"
            className="h-10 flex-1 bg-transparent text-xs text-ink outline-none placeholder:text-faint"
          />
        </div>
        <div className="flex-1 space-y-4 overflow-y-auto px-4 py-4">
          {entries.map((entry) => (
            <section key={entry.term}>
              <h3 className="text-[12px] font-medium text-ink">{entry.term}</h3>
              <p className="mt-0.5 text-[11px] text-accent">{entry.short}</p>
              <p className="mt-1 text-[10px] leading-relaxed text-muted">{entry.detail}</p>
            </section>
          ))}
          {!entries.length ? <p className="py-8 text-center text-[11px] text-faint">No matching term.</p> : null}
        </div>
        <div className="border-t border-line px-4 py-2 text-[9px] leading-relaxed text-faint">
          Definitions are educational. Statistics depend on sample, method, and data provenance.
        </div>
      </aside>
    </div>
  );
}
