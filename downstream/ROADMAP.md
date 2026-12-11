# Downstream roadmap

## Phase 0 — Public repository security

- [ ] Verify repository controls and full-history secret scan.
- [ ] Audit inherited workflows, prevent fork publishing, pin actions and validate restricted CI before enabling it; require passing checks on main.
- [ ] Resolve and audit actual dependency sets; triage legacy pinned-manifest advisories.
- [ ] Review a minimal safe scan definition and IAM permissions before recommending a CloudShell scan workflow.

## Phase 1 — HTML report MVP

- [ ] Verify `scan.py` output contracts against pinned upstream fixtures: single-account and Organizations scans, regional directories, nested responses, empty and invalid JSON, errors and summary files.
- [ ] Implement a standalone generator under `downstream/` with no AWS API calls and no additional runtime dependencies.
- [ ] Produce a self-contained HTML file with service/account/region navigation, search, filters, and readable nested settings; keep original values and provenance visible.
- [ ] Report parse failures and unknown/unsupported layouts explicitly; never silently drop files. Explain that missing scan results cannot establish absence of resources.
- [ ] Escape HTML/JavaScript-sensitive input, avoid external assets and requests, document sensitive output handling. Use fictional sample data only.
- [ ] Add deterministic unit and offline browser tests, including malformed JSON and hostile strings; verify upstream behavior remains unchanged.
- [ ] Document and validate CloudShell and local workflows, download/open behavior, supported Python versions, limitations, and cost/permission caveats.
- [ ] Obtain independent review and approve the first release only after acceptance criteria pass.

## Phase 2 — Maintenance

- [ ] Add reviewed upstream update detection and sync-PR automation (no automatic merge).
- [ ] Track supported upstream versions and add compatibility tests for output format changes.
- [ ] Evaluate improvements to report readability, optional masking, snapshot comparison and print views only after MVP acceptance and demonstrated need.

Out of scope initially: replacement scanners, new AWS API calls, persistent services, AI, Excel generation, architecture diagrams, automatic release publishing.
