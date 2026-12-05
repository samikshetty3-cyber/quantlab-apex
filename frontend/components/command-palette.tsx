"use client";

import { ArrowRight, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { apiFetch } from "@/lib/api";
import type { AssetList, DatasetMeta } from "@/lib/types";

export interface PaletteItem {
  href: string;
  label: string;
  group: string;
  keywords?: string;
}

export function CommandPalette({
  open,
  onClose,
  items,
}: {
  open: boolean;
  onClose: () => void;
  items: PaletteItem[];
}) {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [query, setQuery] = useState("");
  const [assets, setAssets] = useState<DatasetMeta[]>([]);
  const [active, setActive] = useState(0);
  const [assetError, setAssetError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    setQuery("");
    setActive(0);
    const focus = window.setTimeout(() => inputRef.current?.focus(), 20);
    void apiFetch<AssetList>("/v1/market/assets")
      .then((result) => {
        setAssets(result.assets);
        setAssetError(null);
      })
      .catch(() => setAssetError("Dataset list unavailable while the API is offline."));
    return () => window.clearTimeout(focus);
  }, [open]);

  const results = useMemo(() => {
    const normalized = query.trim().toLowerCase();
    const pages = items.filter(
      (item) =>
        !normalized ||
        item.label.toLowerCase().includes(normalized) ||
        item.group.toLowerCase().includes(normalized) ||
        (item.keywords ?? "").toLowerCase().includes(normalized),
    );
    const datasets = assets
      .filter(
        (asset) =>
          !normalized ||
          asset.ticker.toLowerCase().includes(normalized) ||
          asset.name.toLowerCase().includes(normalized) ||
          asset.sector.toLowerCase().includes(normalized),
      )
      .slice(0, 8)
      .map((asset) => ({
        href: `/data?ticker=${encodeURIComponent(asset.ticker)}`,
        label: `${asset.ticker} · ${asset.name}`,
        group: "Datasets",
        keywords: `${asset.sector} ${asset.source}`,
      }));
    return [...pages, ...datasets];
  }, [query, items, assets]);

  useEffect(() => {
    if (active >= results.length) setActive(0);
  }, [results.length, active]);

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") onClose();
      if (event.key === "ArrowDown") {
        event.preventDefault();
        setActive((current) => (results.length ? (current + 1) % results.length : 0));
      }
      if (event.key === "ArrowUp") {
        event.preventDefault();
        setActive((current) => (results.length ? (current - 1 + results.length) % results.length : 0));
      }
      if (event.key === "Enter" && results[active]) {
        event.preventDefault();
        router.push(results[active].href);
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, results, active, onClose, router]);

  if (!open) return null;

  let lastGroup = "";
  return (
    <div className="fixed inset-0 z-[80]" role="presentation">
      <button type="button" className="absolute inset-0 bg-black/65" onClick={onClose} aria-label="Close command palette" />
      <div
        role="dialog"
        aria-modal="true"
        aria-label="Command palette and global search"
        className="absolute left-1/2 top-[12vh] w-[min(680px,calc(100vw-24px))] -translate-x-1/2 border border-line-strong bg-surface shadow-2xl"
      >
        <div className="flex items-center gap-2 border-b border-line px-3">
          <Search className="size-4 text-faint" aria-hidden />
          <input
            ref={inputRef}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Search pages, datasets, and tools…"
            aria-label="Search pages and datasets"
            className="h-12 flex-1 bg-transparent text-sm text-ink outline-none placeholder:text-faint"
          />
          <kbd className="border border-line px-1.5 py-0.5 font-mono text-[9px] text-faint">ESC</kbd>
        </div>
        <div className="max-h-[54vh] overflow-y-auto py-1" role="listbox" aria-label="Search results">
          {results.length ? (
            results.map((item, index) => {
              const header = item.group !== lastGroup ? item.group : null;
              lastGroup = item.group;
              return (
                <div key={`${item.group}-${item.href}-${item.label}`}>
                  {header ? <div className="label-caps px-3 pb-1 pt-2.5">{header}</div> : null}
                  <button
                    type="button"
                    role="option"
                    aria-selected={index === active}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => {
                      router.push(item.href);
                      onClose();
                    }}
                    className={`flex w-full items-center gap-2 px-3 py-1.5 text-left text-[11px] ${
                      index === active ? "bg-accent-soft text-ink" : "text-muted hover:bg-panel"
                    }`}
                  >
                    <span className="min-w-0 flex-1 truncate">{item.label}</span>
                    <ArrowRight className="size-3 shrink-0 text-faint" aria-hidden />
                  </button>
                </div>
              );
            })
          ) : (
            <div className="px-3 py-8 text-center text-[11px] text-faint">
              No matching page or dataset.{assetError ? ` ${assetError}` : ""}
            </div>
          )}
        </div>
        <div className="flex items-center justify-between border-t border-line px-3 py-1.5 text-[9px] text-faint">
          <span>↑ ↓ navigate · ↵ open</span>
          <span>Datasets navigate to the Data Explorer</span>
        </div>
      </div>
    </div>
  );
}
