import * as React from "react";

import { cn } from "@/lib/utils";

export function Field({
  label,
  hint,
  htmlFor,
  className,
  children,
}: {
  label: string;
  hint?: string;
  htmlFor?: string;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <label htmlFor={htmlFor} className="label-caps block">
        {label}
      </label>
      {children}
      {hint ? <p className="text-[10px] leading-snug text-faint">{hint}</p> : null}
    </div>
  );
}

export function CheckboxRow({
  label,
  checked,
  onChange,
  disabled,
}: {
  label: string;
  checked: boolean;
  onChange: (next: boolean) => void;
  disabled?: boolean;
}) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-[11px] text-muted">
      <input
        type="checkbox"
        checked={checked}
        disabled={disabled}
        onChange={(event) => onChange(event.target.checked)}
        className="size-3.5 cursor-pointer appearance-none rounded-xs border border-line-strong bg-input checked:border-accent checked:bg-accent disabled:cursor-not-allowed"
      />
      <span className="truncate">{label}</span>
    </label>
  );
}
