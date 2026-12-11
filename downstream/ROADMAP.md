# Downstream roadmap

## Phase 0 — Public repository security and risk triage

- [ ] Verify repository controls and full-history secret scan.
- [ ] Audit inherited workflows, prevent fork publishing, pin actions and validate restricted CI before enabling it; require passing checks on main.
- [ ] Classify inherited alerts by affected execution/install path, ownership and evidence; track upstream fixes. Do not require wholesale remediation of unrelated upstream dependencies before beginning the HTML MVP.
- [ ] For any supported combined scanner/report workflow, resolve and audit its actual dependencies and review a minimal safe scan definition and IAM permissions before recommending it. This gate is separate from offline HTML development.

## Phase 1 — HTML report MVP

Development with synthetic fixtures may proceed while upstream-only triage is ongoing. Before release, satisfy the applicable offline-generator and repository/distribution security gates in [SECURITY.md](SECURITY.md).

- [ ] Verify `scan.py` output contracts against pinned upstream fixtures: single-account and Organizations scans, regional directories, nested responses, empty and invalid JSON, errors and summary files.
- [ ] Implement a standalone generator under `downstream/` with no AWS API calls and no additional runtime dependencies.
- [ ] Produce a self-contained HTML file with service/account/region navigation, search, filters, and readable nested settings; keep original values and provenance visible.
- [ ] Report parse failures and unknown/unsupported layouts explicitly; never silently drop files. Explain that missing scan results cannot establish absence of resources.
- [ ] Escape HTML/JavaScript-sensitive input, avoid external assets and requests, document sensitive output handling. Use fictional sample data only.
- [ ] Add deterministic unit and offline browser tests, including malformed JSON and hostile strings; verify upstream behavior remains unchanged.
- [ ] Document and validate CloudShell and local workflows, download/open behavior, supported Python versions, limitations, and cost/permission caveats.
- [ ] Obtain independent review and approve the first release only after acceptance criteria pass.

## Phase 2 — Maintenance

- [ ] Add reviewed upstream update detection and sync-PR automation (no automatic merge); review upstream changes and alerts at least weekly and promptly for material findings.
- [ ] Track supported upstream versions and add compatibility tests for output format changes.
- [ ] Evaluate improvements to report readability, optional masking, snapshot comparison and print views only after MVP acceptance and demonstrated need.

Out of scope initially: replacement scanners, new AWS API calls, persistent services, AI, Excel generation, architecture diagrams, automatic release publishing.
