# Security policy

## Supported versions

QuantLab is pre-1.0. Security fixes target `main` and the latest local release
candidate. No long-term support branches exist.

| Version | Supported |
| --- | --- |
| 0.2.x | Yes |
| 0.1.x | No |

## Reporting a vulnerability

Please **do not open a public issue** for security problems. Use the repository's
private **Security → Report a vulnerability** channel (GitHub Security
Advisories). Include:

- affected version/commit and component,
- reproduction steps or a proof of concept,
- impact assessment (data exposure, code execution, denial of service),
- any suggested mitigation.

We aim to acknowledge within 7 days, assess within 14 days, and coordinate
disclosure after a fix. These are best-effort targets, not contractual SLAs.

## Threat model and posture

QuantLab is a **local, single-user research application**. It has no
authentication, authorization, TLS, or multi-tenant isolation. Binding is to
loopback by default. Do not expose it directly to a network you do not control.

### Implemented controls

- **Input validation:** Pydantic bounds tickers, dates, windows, horizons, seeds,
  confidence levels, simulation counts, universe sizes, and weights. Unknown or
  invalid values return HTTP 422. NaN/infinity are rejected where meaningful.
- **No arbitrary code execution:** strategies and research methods are enums of
  built-in implementations. No `eval`, `exec`, dynamic import of user input, or
  user-supplied Python.
- **Upload controls:** CSV or Parquet, one series, ≤ 5 MB (configurable 1–50),
  required `date`/`close`, positive finite closes, ≥ 60 valid rows. Files are
  stored under generated `UP-` identifiers; original filenames never become
  filesystem paths, preventing traversal.
- **Request bounds:** declared body size capped at 10 MB by default (1–100,
  configurable); simulation count ≤ 20,000; horizon ≤ 2,520 days; portfolio
  universe ≤ 10; correlation set ≤ 8.
- **Rate limiting:** in-process fixed-window limit on state-changing methods
  (default 240/minute per client, configurable, `0` disables). It is a resource
  guard, not a security boundary; it resets on restart and is not shared across
  workers.
- **Response headers:** `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`,
  `Referrer-Policy: no-referrer`, restrictive `Permissions-Policy`, API CSP, and
  `Cache-Control: no-store` on API responses.
- **Safe CORS:** explicit configured origins, local frontend by default; no
  wildcard with credentials.
- **SQL:** parameterized `sqlite3` queries; no interpolation of user values.
- **Error hygiene:** expected domain errors map to readable messages with a
  machine-readable type; unhandled exceptions are logged server-side and returned
  without tracebacks or local paths.
- **Secrets:** no API keys are required for bundled features. `.env*` is
  gitignored; `.env.example` documents variables only.
- **Local data:** uploads and SQLite are written only under configured data/var
  directories. Reports escape user text in the UI, but generated Markdown should
  be treated as untrusted when rendered elsewhere.

### Known limitations

- No authentication, per-user isolation, encryption at rest, or audit log.
- Rate limiting is per process and can be bypassed by spoofed client addresses or
  multiple workers.
- SQLite and uploads are single-node.
- Uploaded files persist until an operator deletes them.
- No SBOM, artifact signing, or supply-chain attestation yet.
- Dependency advisories are not automatically gated in CI.
- Docker/Compose files were not built or hardened in this environment.
- No browser was available, so client-side XSS/accessibility behavior was not
  exercised in a real engine; React escaping is relied upon and the only inline
  script is a static theme initializer.

## Deployment guidance

Before any shared deployment:

1. Put the API behind TLS and an authenticated reverse proxy.
2. Restrict CORS to the exact frontend origin.
3. Enforce rate and body-size limits at the proxy as well.
4. Run as a non-root user with a read-only filesystem except `backend/var` and
   `backend/data/uploads`.
5. Replace or wrap the local SQLite store for concurrent users.
6. Encrypt backups; never expose uploads or `backend/var` publicly.
7. Inject provider credentials via a secret manager; never commit or log them.
8. Add monitoring, log redaction, and a retention policy.

## Dependency vulnerabilities

Runtime bounds are in `backend/requirements.txt`; frontend and test dependencies
are locked in `frontend/package-lock.json` and the SDK `pyproject.toml`. Run
`pip list --outdated`, `npm audit`, and `pip-audit` periodically. Report
exploitable issues through the private channel.

Latest audit (2026-12-04): `pip-audit -r backend/requirements.txt` reported
PYSEC-2026-1845 for pytest 8.4.2 (a test-only dependency, fixed in 9.0.3). The
pin was raised to `pytest>=9,<10`; the suite passes on pytest 9.2.0 and a rerun
of pip-audit is clean.

### Optional bearer-token gate

Set `QUANTLAB_API_TOKEN` to a long random value to require the header
`Authorization: Bearer <token>` (or `X-QuantLab-Token`) on `/api/*`. Health,
`/openapi.json`, `/docs`, and `/redoc` remain public for probes and integrators.
Comparison is constant-time. The bundled UI does not send a token, so this mode
is for API-only deployments or for a reverse proxy that injects the header
server-side, for example:

```nginx
location /api/ {
    proxy_set_header Authorization "Bearer $quantlab_api_token";
    proxy_pass http://127.0.0.1:8000;
}
```

This is a shared secret, not user authentication: it provides no per-user
identity, authorization levels, or audit trail. Multi-user deployment still
requires an identity provider, TLS, and external rate limiting.

## Out of scope

- Issues requiring a compromised host or browser.
- Social engineering of maintainers.
- Volumetric denial of service without realistic local impact.
- Reports that only demonstrate the documented absence of authentication when
  the service is intentionally exposed without a proxy; these are accepted as
  hardening suggestions, not vulnerabilities in the local model.
