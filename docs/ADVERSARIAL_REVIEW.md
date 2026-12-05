# Adversarial review

A self-review conducted as eight skeptical perspectives. No external expert
participated, and nothing here should be read as peer review or endorsement.
Each section lists the strongest criticism, what the repository does about it,
and what remains true after the fix.

## 1. Quantitative researcher

**Criticism.** Most of the platform runs on a synthetic universe, so the
impressive-looking equity curves and factor loadings are artefacts of a
generator. Presenting them beside a real long-run series invites over-reading.

**Response.** Every response carries `data_notice.is_synthetic`, the UI shows a
persistent warning, the long-run page explicitly contrasts itself with `QLX-*`
series, and the research reports label synthetic components. The documentation
states that no empirical claim follows from synthetic results.

**Remains.** A visitor who ignores the labels can still mistake a synthetic
Sharpe for evidence. The only complete fix is to bundle more real data, which
licensing does not allow here.

## 2. Financial econometrician

**Criticism.** The long-run break tests use permutation nulls that assume
exchangeability, which volatility clustering violates. Variance ratios overlap
observations. The post-1946 comparison was not pre-specified.

**Response.** All three caveats are printed next to the results and repeated in
the methodology. P-values are labelled approximate. The study is classified as
descriptive, not confirmatory, and a Bonferroni threshold is stated rather than
silently applied.

**Remains.** The inference is weaker than a reader might wish; the honest fix is
a bootstrap that preserves clustering and a pre-registered replication, neither
of which exists.

## 3. Cybersecurity reviewer

**Criticism.** A local-first app with a shared-secret token is not "secure". There
is no authentication, no authorization, no per-user isolation, no TLS, and the
rate limiter is per-process memory that resets on restart.

**Response.** The repository never claims production security. `SECURITY.md` and
`FINAL_APEX_REPORT.md` list the missing controls as release blockers. Inputs are
bounded by Pydantic, uploads are size-limited and parsed rather than executed,
SQL is parameterized, errors are generic, and the workflow engine cannot run user
code.

**Remains.** Anyone exposing this to the internet without a proxy and auth is
taking a real risk. That warning is repeated in the README, deployment guide, and
report.

## 4. Software engineering reviewer

**Criticism.** Types are duplicated between Python and TypeScript by hand, so
they can drift. There is no Git history in this environment. Coverage of the
workflow engine is below the rest of the codebase.

**Response.** Hand-written types are a deliberate small contract, and the browser
audit plus integration tests would catch most drift. Workflow coverage was raised
from 84% to 88% with execution tests for the returns and volatility nodes, unused
outputs, and non-integer parameters. Checkpoint instructions exist because Git is
unavailable.

**Remains.** No type generation, no migration story, and no signed release. These
are listed as future work, not solved problems.

## 5. Accessibility specialist

**Criticism.** The audit is Chromium-only. It counts unlabelled controls but does
not run axe, does not test screen-reader announcements, 200% zoom, or forced
colours. SVG nodes are keyboard-focusable but the graph is not a full alternative
to the table.

**Response.** Every control has a programmatic name, there is a skip link, focus
styles are consistent, tables duplicate the graph data, charts carry aria labels,
and the mobile drawer is keyboard-operable. Limitations are stated in the browser
audit and the final report.

**Remains.** A real WCAG audit and cross-browser testing are not done. Claiming
accessibility compliance would be false.

## 6. Open-source maintainer

**Criticism.** No Git history means no review trail, no tags, and no way to
bisect. The codebase is large for a solo maintainer, and several documents overlap.

**Response.** The README, contribution guide, security policy, code of conduct,
templates, and CI workflow exist. Documents are indexed and each has a single
purpose. The final report gives exact publication commands.

**Remains.** Until the user initialises Git and makes the first commit, none of
the release infrastructure is exercised. That is a hard blocker, not a detail.

## 7. Data licensing reviewer

**Criticism.** Committing the Shiller snapshot and FRED series may conflict with
provider terms; redistribution rights are not established by this repository.

**Response.** Provenance, retrieval dates, and known limitations are recorded.
Bundles contain derived statistics and fingerprints rather than redistributed raw
third-party data. `docs/DATA_LICENSES.md` tells reusers to verify current terms.

**Remains.** The repository cannot grant rights it does not hold. A public release
should re-check both providers' terms; if redistribution is not permitted, the
snapshot must be replaced by a fetch-at-setup step.

## 8. University professor

**Criticism.** The research studies are working papers, not publications. Study C
and Study E are missing entirely. The founder cannot yet claim to have derived the
methods independently.

**Response.** Studies A, B, and D are reproducible, uncertainty-aware, and contain
explicit limitations. The founder guide states plainly which work was AI-assisted
and provides a 30-day curriculum and interview preparation so the founder can
defend the work.

**Remains.** Depth of personal understanding is not established by a document. It
is established by explaining the code and the statistics unaided, which is the
point of the guide.

## Cross-cutting criticisms that survived

1. **Synthetic-data gravity.** The platform's centre of mass is still synthetic.
2. **Single-host verification.** Everything was verified on one Linux machine, one
   Chromium build, and one Python version.
3. **No external users.** There is no evidence anyone else has run it.
4. **Limited real-data breadth.** One equity series and one macro snapshot is not
   a research data platform.
5. **Missing signature features.** Market Time Machine, Strategy Arena
   aggregation, and saved workspaces are absent.

These are reported in the final report rather than smoothed over. The release is
defensible because it states them, not because they do not exist.
