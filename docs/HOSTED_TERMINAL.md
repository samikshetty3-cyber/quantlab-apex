# Full hosted terminal candidate

Use the actual Next.js frontend, not demo-site/build.py. Hosted FastAPI entrypoint is hosted_app:app, never app.main:app. The backend reuses the original analytical routers and schemas, with explicit allowlists and a bounded single-worker request budget. Synthetic QLX data only; no uploads, no shared projects or historical snapshots. Research Studio persistence remains local-only until browser-isolated storage is implemented. The public website must label this limitation.

Render free service: root backend, build pip install -r requirements.txt, start uvicorn hosted_app:app --host 0.0.0.0 --port $PORT --workers 1 --limit-concurrency 16. Set OPENBLAS_NUM_THREADS=1, OMP_NUM_THREADS=1, MKL_NUM_THREADS=1. Free RAM/CPU limits require measurement; do not upgrade without approval. Vercel Hobby can host Next.js for noncommercial use; root frontend, set BACKEND_URL to verified HTTPS Render origin and NEXT_PUBLIC_QUANTLAB_HOSTED=1. Keep automatic deployment off until CI and browser checks pass. Existing Pages static demo stays live until actual terminal is verified.

Provider provisioning and deployed browser verification are not completed by this commit.
