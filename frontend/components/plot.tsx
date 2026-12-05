"use client";

import { Download } from "lucide-react";
import type { Config, Data, Layout } from "plotly.js";
import { useEffect, useRef, useState } from "react";

import { safeFilename } from "@/lib/download";
import { cn } from "@/lib/utils";

export const CHART_COLORS = {
  accent: "#1199a8",
  accentSoft: "rgba(17, 153, 168, 0.14)",
  positive: "#1a9a72",
  negative: "#d1535c",
  warning: "#b07d1a",
  muted: "#7b8fa6",
  faint: "#9aabba",
  violet: "#8b7bd8",
  grid: "#2a3d57",
  zero: "#aebfd1",
};

export const BASE_LAYOUT: Partial<Layout> = {
  paper_bgcolor: "rgba(0,0,0,0)",
  plot_bgcolor: "rgba(0,0,0,0)",
  font: { color: "#93a4bb", family: "Inter, system-ui, sans-serif", size: 11 },
  margin: { l: 52, r: 16, t: 16, b: 34 },
  xaxis: {
    gridcolor: CHART_COLORS.grid,
    zerolinecolor: CHART_COLORS.zero,
    linecolor: CHART_COLORS.grid,
    tickfont: { size: 10, color: "#64748b" },
    showspikes: false,
  },
  yaxis: {
    gridcolor: CHART_COLORS.grid,
    zerolinecolor: CHART_COLORS.zero,
    linecolor: CHART_COLORS.grid,
    tickfont: { size: 10, color: "#64748b" },
    separatethousands: true,
  },
  legend: {
    orientation: "h",
    x: 0,
    y: 1.12,
    font: { size: 10, color: "#93a4bb" },
    bgcolor: "rgba(0,0,0,0)",
  },
  hovermode: "x unified",
  hoverlabel: {
    bgcolor: "#0d1624",
    bordercolor: "#2a3d57",
    font: { color: "#e7eef7", size: 11, family: "Inter, system-ui, sans-serif" },
  },
};

type PlotlyApi = {
  react: (element: HTMLElement, data: Data[], layout: Partial<Layout>, config?: Partial<Config>) => Promise<unknown>;
  purge: (element: HTMLElement) => void;
  downloadImage: (element: HTMLElement, opts: Record<string, unknown>) => Promise<unknown>;
  Plots: { resize: (element: HTMLElement) => void };
};

function cssColor(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

function themedLayout(theme: "dark" | "light"): Partial<Layout> {
  const muted = cssColor("--color-muted", theme === "light" ? "#465b70" : "#93a4bb");
  const faint = cssColor("--color-faint", theme === "light" ? "#64798e" : "#64748b");
  const line = cssColor("--color-line", theme === "light" ? "#d5e0eb" : "#1b2a3d");
  const strong = cssColor("--color-line-strong", theme === "light" ? "#aebfd1" : "#2a3d57");
  const panel = cssColor("--color-panel", theme === "light" ? "#ffffff" : "#0d1624");
  const ink = cssColor("--color-ink", theme === "light" ? "#0f1e2e" : "#e7eef7");
  return {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: { color: muted, family: "Inter, system-ui, sans-serif", size: 11 },
    xaxis: {
      gridcolor: line,
      zerolinecolor: strong,
      linecolor: line,
      tickfont: { size: 10, color: faint },
      showspikes: false,
    },
    yaxis: {
      gridcolor: line,
      zerolinecolor: strong,
      linecolor: line,
      tickfont: { size: 10, color: faint },
      separatethousands: true,
    },
    legend: {
      orientation: "h",
      x: 0,
      y: 1.12,
      font: { size: 10, color: muted },
      bgcolor: "rgba(0,0,0,0)",
    },
    hovermode: "x unified",
    hoverlabel: {
      bgcolor: panel,
      bordercolor: strong,
      font: { color: ink, size: 11, family: "Inter, system-ui, sans-serif" },
    },
  };
}

export function Plot({
  data,
  layout,
  config,
  height = 300,
  className,
  ariaLabel,
  showExport = true,
}: {
  data: Data[];
  layout?: Partial<Layout>;
  config?: Partial<Config>;
  height?: number;
  className?: string;
  ariaLabel: string;
  showExport?: boolean;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const plotlyRef = useRef<PlotlyApi | null>(null);
  const [theme, setTheme] = useState<"dark" | "light">("dark");
  const key = JSON.stringify([data, layout, config, theme]);

  useEffect(() => {
    const read = () => setTheme(document.documentElement.dataset.theme === "light" ? "light" : "dark");
    read();
    const observer = new MutationObserver(read);
    observer.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    let cancelled = false;
    let observer: ResizeObserver | null = null;

    void (async () => {
      const module = await import("plotly.js-dist-min");
      const Plotly = ((module as unknown as { default?: PlotlyApi }).default ??
        (module as unknown as PlotlyApi)) as PlotlyApi;
      if (cancelled || !containerRef.current) return;
      plotlyRef.current = Plotly;
      const base = themedLayout(theme as "dark" | "light");
      const merged = {
        ...base,
        ...layout,
        margin: { ...BASE_LAYOUT.margin, ...(layout?.margin ?? {}) },
        xaxis: { ...base.xaxis, ...(layout?.xaxis ?? {}) },
        yaxis: { ...base.yaxis, ...(layout?.yaxis ?? {}) },
        legend: { ...base.legend, ...(layout?.legend ?? {}) },
        hoverlabel: { ...base.hoverlabel, ...(layout?.hoverlabel ?? {}) },
      } as Partial<Layout>;
      await Plotly.react(containerRef.current, data, merged, {
        displayModeBar: false,
        displaylogo: false,
        responsive: true,
        ...config,
      });
      observer = new ResizeObserver(() => {
        if (containerRef.current && plotlyRef.current) {
          plotlyRef.current.Plots.resize(containerRef.current);
        }
      });
      observer.observe(containerRef.current);
    })();

    return () => {
      cancelled = true;
      observer?.disconnect();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key]);

  useEffect(() => {
    const element = containerRef.current;
    return () => {
      if (element && plotlyRef.current) plotlyRef.current.purge(element);
    };
  }, []);

  const exportPng = async () => {
    const element = containerRef.current;
    if (!element || !plotlyRef.current) return;
    await plotlyRef.current.downloadImage(element, {
      format: "png",
      filename: safeFilename(ariaLabel),
      height,
      width: Math.max(element.clientWidth, 640),
      scale: 2,
    });
  };

  return (
    <div className="relative">
      {showExport ? (
        <button
          type="button"
          onClick={() => void exportPng()}
          className="focus-ring absolute -top-1 right-0 z-10 inline-flex items-center gap-1 border border-line bg-surface/90 px-1.5 py-0.5 text-[9px] text-faint opacity-60 transition-opacity hover:text-ink hover:opacity-100"
          aria-label={`Download chart as PNG: ${ariaLabel}`}
          title="Download chart PNG"
        >
          <Download className="size-2.5" aria-hidden /> PNG
        </button>
      ) : null}
      <div
        ref={containerRef}
        role="img"
        aria-label={ariaLabel}
        className={cn("w-full", className)}
        style={{ height }}
      />
    </div>
  );
}
