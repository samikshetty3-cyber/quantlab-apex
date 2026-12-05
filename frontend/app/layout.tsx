import type { Metadata } from "next";

import { Shell } from "@/components/shell";

import "./globals.css";

export const metadata: Metadata = {
  title: "QuantLab — Quantitative Research Terminal",
  description:
    "Open-source quantitative finance research terminal: backtesting, volatility, risk, Monte Carlo, portfolio optimization, and factor research on transparent data.",
  robots: { index: true, follow: true },
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script
          dangerouslySetInnerHTML={{
            __html: `try{var s=localStorage.getItem('quantlab.theme');var t=s==='light'||s==='dark'?s:(matchMedia('(prefers-color-scheme: light)').matches?'light':'dark');document.documentElement.dataset.theme=t;}catch(e){document.documentElement.dataset.theme='dark';}`,
          }}
        />
      </head>
      <body>
        {process.env.QUANTLAB_PUBLIC_DEMO === "1" ? children : <Shell>{children}</Shell>}
      </body>
    </html>
  );
}
