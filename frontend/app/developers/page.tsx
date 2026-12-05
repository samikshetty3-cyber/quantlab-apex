import { ExternalLink } from "lucide-react";

import { PageHeader } from "@/components/analysis";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TBody, TD, TH, THead, TR, Table, TableWrap } from "@/components/ui/table";

const BACKEND_DOCS = process.env.NEXT_PUBLIC_API_DOCS_URL ?? "http://127.0.0.1:8000/docs";
const OPENAPI = process.env.NEXT_PUBLIC_OPENAPI_URL ?? "http://127.0.0.1:8000/openapi.json";

const endpoints = [
  ["GET", "/api/v1/health", "Service readiness and dataset provenance"],
  ["GET", "/api/v1/meta", "Modules, version, limitations, documentation"],
  ["GET", "/api/v1/market/assets", "List bundled and uploaded datasets"],
  ["GET", "/api/v1/market/prices", "Price history and summary statistics"],
  ["GET", "/api/v1/market/compare", "Cross-sectional performance comparison"],
  ["POST", "/api/v1/datasets/upload", "Validate and store a single-series CSV"],
  ["POST", "/api/v1/backtest/run", "Run a long-only strategy backtest"],
  ["POST", "/api/v1/volatility/analyze", "Rolling vol, regimes, extremes, GARCH"],
  ["POST", "/api/v1/risk/analyze", "Sharpe, Sortino, VaR/CVaR, beta, correlations"],
  ["POST", "/api/v1/montecarlo/simulate", "Seeded GBM simulation"],
  ["POST", "/api/v1/portfolio/optimize", "Mean-variance optimization and frontier"],
  ["POST", "/api/v1/factors/regress", "Factor regression with HAC errors"],
  ["POST", "/api/v1/research/experiments", "Persist a reproducible experiment"],
  ["GET", "/api/v1/research/experiments/{id}/results.csv", "Download equity results"],
  ["GET", "/api/v1/research/experiments/{id}/report.md", "Download methodology report"],
  ["GET", "/api/v1/macro/status", "Macro integration readiness (no data)"],
] as const;

const sdkExample = `from quantlab_sdk import QuantLabClient

client = QuantLabClient("http://127.0.0.1:8000")

result = client.backtest(
    ticker="QLX-ALPHA",
    strategy="ma_crossover",
    fast_window=20,
    slow_window=100,
    cost_bps=10,
    start="2015-01-01",
)
print(result["metrics"]["sharpe_ratio"])

mc = client.monte_carlo("QLX-ALPHA", simulations=2000, horizon_days=252, seed=42)
print(mc["terminal"]["median"])`;

const curlExample = `curl -s http://127.0.0.1:8000/api/v1/health | python -m json.tool

curl -s -X POST http://127.0.0.1:8000/api/v1/backtest/run \\
  -H 'Content-Type: application/json' \\
  -d '{
    "ticker": "QLX-ALPHA",
    "strategy": "ma_crossover",
    "fast_window": 20,
    "slow_window": 100,
    "cost_bps": 10,
    "start": "2015-01-01"
  }' | python -m json.tool`;

const uploadExample = `curl -s -X POST http://127.0.0.1:8000/api/v1/datasets/upload \\
  -F 'file=@my-prices.csv'

# Required columns: date, close
# Optional columns: open, high, low, volume
# Bounds: 5 MB, one series, at least 60 valid rows`;

export default function DevelopersPage() {
  return (
    <div>
      <PageHeader
        eyebrow="Platform · Developer surface"
        title="Developer Platform"
        description="QuantLab exposes every analytical capability through a documented FastAPI REST API with OpenAPI schemas, plus a thin Python SDK. All computations are server-side and every response carries its data provenance."
        actions={
          <Button variant="secondary" size="sm" asChild>
            <a href={BACKEND_DOCS} target="_blank" rel="noreferrer">
              <ExternalLink /> OpenAPI docs
            </a>
          </Button>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <div>
              <CardTitle>REST endpoints</CardTitle>
              <CardDescription>Versioned under /api/v1. Interactive documentation at /docs; raw schema at /openapi.json.</CardDescription>
            </div>
            <Badge variant="accent">v1</Badge>
          </CardHeader>
          <CardContent className="p-0">
            <TableWrap>
              <Table>
                <THead>
                  <tr>
                    <TH>Method</TH>
                    <TH>Path</TH>
                    <TH>Purpose</TH>
                  </tr>
                </THead>
                <TBody>
                  {endpoints.map(([method, path, purpose]) => (
                    <TR key={`${method}-${path}`}>
                      <TD className="font-mono text-[9px] text-accent">{method}</TD>
                      <TD className="font-mono text-[10px] text-ink">{path}</TD>
                      <TD className="whitespace-normal text-[10px]">{purpose}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            </TableWrap>
          </CardContent>
          <CardContent className="border-t border-line py-2.5">
            <div className="flex flex-wrap gap-4 text-[10px] text-faint">
              <a href={BACKEND_DOCS} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">
                Swagger UI <ExternalLink className="size-2.5" />
              </a>
              <a href={OPENAPI} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-accent hover:underline">
                OpenAPI JSON <ExternalLink className="size-2.5" />
              </a>
              <span>Local defaults shown; set BACKEND_URL / NEXT_PUBLIC_API_DOCS_URL for deployments.</span>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle>Run the stack</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
              <code className="block border border-line bg-input px-2.5 py-2 font-mono text-[10px]">
                python -m venv .venv{"\n"}
                .venv/bin/pip install -r backend/requirements.txt{"\n"}
                .venv/bin/python backend/scripts/generate_demo_data.py{"\n"}
                cd backend && ../.venv/bin/uvicorn app.main:app --reload
              </code>
              <code className="block border border-line bg-input px-2.5 py-2 font-mono text-[10px]">
                cd frontend{"\n"}
                npm install{"\n"}
                npm run dev
              </code>
              <p className="text-[10px] text-faint">
                Frontend proxies /api/v1 to 127.0.0.1:8000. Override with BACKEND_URL.
              </p>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Python SDK</CardTitle>
              <Badge variant="outline">sdk/python</Badge>
            </CardHeader>
            <CardContent className="space-y-2 text-[11px] leading-relaxed text-muted">
              <code className="block border border-line bg-input px-2.5 py-2 font-mono text-[10px]">
                pip install -e sdk/python
              </code>
              <pre className="overflow-x-auto border border-line bg-input px-2.5 py-2 font-mono text-[10px] leading-relaxed text-muted">
                {sdkExample}
              </pre>
              <p className="text-[10px] text-faint">
                The SDK raises typed errors with HTTP status and server detail; it performs no client-side math.
              </p>
            </CardContent>
          </Card>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>cURL examples</CardTitle>
            <Badge variant="outline">no auth</Badge>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto border border-line bg-input px-3 py-2 font-mono text-[10px] leading-relaxed text-muted">
              {curlExample}
            </pre>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>CSV upload contract</CardTitle>
            <Badge variant="outline">validated</Badge>
          </CardHeader>
          <CardContent>
            <pre className="overflow-x-auto border border-line bg-input px-3 py-2 font-mono text-[10px] leading-relaxed text-muted">
              {uploadExample}
            </pre>
            <p className="mt-2 text-[10px] leading-relaxed text-faint">
              Validation rejects missing date/close columns, multi-ticker files, non-positive or non-finite closes, fewer
              than 60 rows, and files over 5 MB. Server-generated identifiers prevent path traversal; filenames are
              never used as storage paths.
            </p>
          </CardContent>
        </Card>
      </div>

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Error contract & security</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-4 text-[11px] leading-relaxed text-muted md:grid-cols-2">
          <div>
            <div className="label-caps mb-1.5">Errors</div>
            <p>
              Expected failures return HTTP 422 with a human-readable <code className="text-accent">detail</code>, an
              error <code className="text-accent">type</code> (data_error, insufficient_data, optimization_error), and,
              for insufficient samples, <code className="text-accent">required</code> and{" "}
              <code className="text-accent">available</code> counts. Pydantic validation errors include field locations.
              No stack traces are returned.
            </p>
          </div>
          <div>
            <div className="label-caps mb-1.5">Security posture</div>
            <p>
              No secrets are required for the core workflow. The API performs no arbitrary code execution, validates all
              inputs with bounded schemas, restricts CORS origins, and stores uploads under generated identifiers. The
              local build has no authentication: do not expose it directly to the internet. Macro provider credentials,
              when implemented, must come from environment variables only.
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
