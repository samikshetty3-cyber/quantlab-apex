"use client";

import { Search } from "lucide-react";
import { useEffect, useId, useState } from "react";

import { controlClass } from "@/components/ui/input";
import type { DatasetMeta } from "@/lib/types";
import { cn } from "@/lib/utils";

function labelFor(asset: DatasetMeta): string {
  return `${asset.ticker} · ${asset.name}`;
}

export function AssetSelect({
  assets,
  value,
  onChange,
  id,
  className,
}: {
  assets: DatasetMeta[];
  value: string;
  onChange: (ticker: string) => void;
  id?: string;
  className?: string;
}) {
  const generatedId = useId();
  const listId = `${id ?? generatedId}-assets`;
  const selected = assets.find((asset) => asset.ticker === value);
  const [draft, setDraft] = useState(selected ? labelFor(selected) : value);

  useEffect(() => {
    setDraft(selected ? labelFor(selected) : value);
  }, [selected, value]);

  return (
    <div className={cn("relative", className)}>
      <Search className="pointer-events-none absolute left-2 top-1/2 size-3 -translate-y-1/2 text-faint" aria-hidden />
      <input
        id={id}
        list={listId}
        value={draft}
        onChange={(event) => {
          setDraft(event.target.value);
          const match = assets.find(
            (asset) => event.target.value === labelFor(asset) || event.target.value === asset.ticker,
          );
          if (match) onChange(match.ticker);
        }}
        onBlur={() => setDraft(selected ? labelFor(selected) : value)}
        placeholder="Search ticker or name"
        autoComplete="off"
        spellCheck={false}
        className={cn(controlClass, "pl-7 font-mono text-[11px]")}
      />
      <datalist id={listId}>
        {assets.map((asset) => (
          <option key={asset.ticker} value={labelFor(asset)}>
            {asset.sector}
          </option>
        ))}
      </datalist>
    </div>
  );
}
