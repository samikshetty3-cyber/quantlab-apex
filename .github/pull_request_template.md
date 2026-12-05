## Summary

What changed and why? Link the issue or milestone.

## Verification

List the exact commands run and their results:

- [ ] `cd backend && ../.venv/bin/python -m pytest -q`
- [ ] `cd frontend && npx tsc --noEmit && npm test -- --run && npm run build`
- [ ] New or changed calculations checked against an independent reference
- [ ] Data provenance/licensing updated if data changed
- [ ] Documentation/limitations updated

## Scientific review

- [ ] No look-ahead, leakage, or unlabeled synthetic data introduced
- [ ] Units, annualization, and formulas documented
- [ ] Uncertainty and limitations stated where results are reported
- [ ] No fabricated metrics, users, or integrations

## Security

- [ ] Inputs bounded; no arbitrary code or shell execution
- [ ] No secrets, personal data, or proprietary datasets committed
- [ ] Error paths do not expose tracebacks or filesystem paths

## Notes for reviewers

Tradeoffs, follow-ups, and anything intentionally left out.
