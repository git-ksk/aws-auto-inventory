# Downstream roadmap

## Phase 0 — Public repository security and risk triage

- [x] Verify repository controls and disposition historical secret-scan candidates.
  - [x] Repository controls verified; Gitleaks full-ref history scan performed.
  - [x] All five credential-leak candidates dispositioned by field semantics (two EC2 ClientToken values, three public Unsplash collection share keys); see SECURITY.md. No live validation or credential disclosure.
- [ ] Audit inherited workflows, prevent fork publishing, pin actions and validate restricted CI before enabling it; require passing checks on main.
  - [x] Prepare repository guards, immutable action references and downstream read-only CI; pass local syntax and policy tests.
  - [x] Merge CI safeguards; verify repository Actions settings and inherited workflow disablement, enable and exercise downstream CI, and configure required checks (PR #4; first run 48814739305).
  - [ ] Review actual action/dependency security and add upstream/downstream regression coverage before release.
- [ ] Classify inherited alerts by affected execution/install path, ownership and evidence; track upstream fixes.
  - [x] All 53 indexed alerts are in the legacy pinned manifest, outside the standalone standard-library renderer and the separately pinned test environment. Keep alerts open; integrated scanner and advisory-specific exposure triage remain pending. Do not require wholesale remediation of unrelated upstream dependencies before beginning the HTML MVP.
- [ ] For any supported combined scanner/report workflow, resolve and audit its actual dependencies and review a minimal safe scan definition and IAM permissions before recommending it. This gate is separate from offline HTML development.

## Phase 1 — HTML report MVP

Follow the fixed MVP scope, generic rendering contract and test strategy in [DESIGN.md](DESIGN.md). Development with synthetic fixtures may proceed while upstream-only triage is ongoing. Before release, satisfy the applicable offline-generator and repository/distribution security gates in [SECURITY.md](SECURITY.md).

- [x] Verify initial `scan.py` output contracts at the pinned upstream baseline with synthetic fixtures and Moto: single-account and Organizations, two regions, nested responses, empty/failed calls and summary files; malformed inputs covered by unit tests. Live AWS and full API coverage are not implied.
- [x] Implement initial standalone generator under `downstream/` with no AWS API calls and no additional runtime dependencies.
- [x] Produce a self-contained HTML file with service/account/region/API navigation, search, filters, readable nested settings, Japanese/English UI, copy fallback and print styling; preserve original keys, values, types and provenance for unknown services/fields without custom mappings.
- [x] Report parse failures and unknown/unsupported layouts explicitly; never silently drop files. Explain that missing scan results cannot establish absence of resources.
- [x] Escape HTML/JavaScript-sensitive input, avoid external assets and requests, document sensitive output handling. Use fictional sample data only.
- [ ] Add deterministic value-fidelity, error, security and offline Chromium/WebKit E2E tests; verify upstream behavior remains unchanged.
  - [x] Initial local unit tests for value fidelity, layout, diagnostics, injection, limits and overwrite protection.
  - [x] In-process Moto integration for the unchanged upstream scanner, with fake credentials, network guards and all generated JSON values compared against rendered HTML.
  - [x] Local offline Chromium/WebKit E2E (English/Japanese and no-JavaScript readability), with no observed HTTP(S) requests.
  - [x] Initial browser CI passed (run 48818380421); local CLI sample and multi-Python smoke tests added.
  - [x] Expanded CI passed (run 48820212198); upstream legacy test collection attempted with the current pinned Moto, blocked by removed mock_s3 API. Do not claim the upstream full suite passed.
  - [x] Independent code review and limited re-review of two corrected resource-limit blockers; final code CI 48823825165 passed.
  - [x] Legacy upstream suite failure is a known collector limitation, outside the standalone renderer distribution; current Moto integration and downstream CI passed. No claim of full upstream regression.
- [x] Define scale limits and acceptance thresholds before formal acceptance; measure representative large synthetic fixtures and document limits in [browser/PERFORMANCE.md](browser/PERFORMANCE.md).
- [x] Document local operation, download/open behavior, supported Python versions and limitations. CloudShell is an optional execution environment, not a standalone report milestone.
  - [x] Standalone archive smoke test passed on local Python 3.9/3.13/3.14; synthetic CloudShell smoke steps documented.
  - [ ] Optional CloudShell compatibility smoke if separately authorized; live scanner workflow remains separately gated. Not a release prerequisite for the offline renderer.
- [x] Publish initial standalone offline release after explicit merge/release approval and final candidate CI.
  - [x] Independent code review and limited re-review completed.
  - [x] Prepare version 0.1.0 and separate release notes/allowlist.
  - [x] Harden CI contract, negative tests, minimum suite counts, archive smoke, legacy Python compatibility and ongoing test dependency audit; local checks passed.
  - [x] Verify new CI checks on GitHub-hosted runner (48828178195 and merged main run 48829630588).
  - [x] Final candidate CI, authorized merge, archive rebuild from merged main and [report-v0.1.0 release](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.1.0).

## Phase 2 — Maintenance

- [x] Add weekly read-only upstream update detection and explicit guarded sync-PR helper (PR #6 merged; first on-demand run 48822354031 passed).
  - [ ] Observe the first scheduled run and the first real changed-upstream sync PR; review alerts at least weekly and promptly for material findings. Unattended write-enabled PR creation is not enabled.
- [x] Track supported upstream SHA independently of downstream SemVer in UPSTREAM_SHA; initial compatibility tests exist.
  - [ ] Record future sync history and rerun full compatibility tests on upstream changes.
- [ ] Continue reviewing usability and real-world needs without introducing mandatory per-service mappings.

Out of scope initially: replacement scanners, new AWS API calls, persistent services, AI, Excel generation, architecture diagrams, automatic release publishing.

## Next product milestones (revised 2026-12-12 JST)

The 0.1.0 standalone renderer is the foundation. Retain offline operation, original values/types, low maintenance and upstream independence. Do not replace the generic renderer with service-specific templates. Version numbers below are planning targets, not release commitments.

### 0.2.0 — Structured parameter views

- [x] Specify a generic, schema-driven-by-shape presentation model before implementation (STRUCTURED_VIEWS.md). Default to vertical key/value parameter sheets with hierarchical navigation and collapsible nested values; keep raw JSON always available.
- [x] Implement optional compact table view for suitable object arrays. Offer tables only where their shape and width are useful; heterogeneous arrays, long values and nested structures must remain readable in the vertical/tree view. Do not guess business identifiers, omit fields or force every array into a table.
- [x] Preserve exact source keys, array order, value types, numeric lexemes, null/empty/missing distinctions and provenance across all views. Provide copy/search, keyboard access, Japanese/English labels, print/PDF styling and a usable no-JavaScript fallback.
- [x] Define bounds on additional HTML/DOM expansion, table width, depth and interaction cost. Measure representative fixtures against documented thresholds before acceptance; no silent truncation or regression of existing resource limits.
- [x] Initial local fidelity, heterogeneous/unknown-shape, hostile-data, no-JavaScript, keyboard, browser, printing and scale regressions passed.
- [x] Initial feature CI 48834809100 (including distribution and Moto) and independent static review passed at 58ee081.
- [x] Additional acceptance remediation: optional table rollback, bounded lazy browsing and legacy raw capacity boundary; both browser engines and local scale gates passed.
- [x] Remediated candidate CI 48839694787 attempt 2 and limited independent re-review passed at 2904bd9; approved merge and [report-v0.2.0 release](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.0) complete.

### 0.2.1 — Focused renderer hardening

- [x] Reproduce resource-density and printed-scope concerns against released versions; implement explicit pre-parse bound and scope metadata while retaining legacy raw output capacity. Initial unit/browser/scale evidence in ACCEPTANCE.md.
- [x] Focused maintainer self-review (user-approved for this patch); exact compact boundary strengthened.
- [x] Final amended-head CI 48901459336 passed, authorized merge and [report-v0.2.1 release](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.1) complete.
- [x] Integrate the corrective release into comparison PR #12 at aa2a02f; integrated CI 48903945635 passed.

### 0.2.2 — Common renderer path safety and compatibility

Tracked by [#15](https://github.com/git-ksk/aws-auto-inventory/issues/15), [milestone](https://github.com/git-ksk/aws-auto-inventory/milestone/1). Planned; not yet implemented or released. Review applies to the existing 0.1/0.2 family as well as the comparison branch.

- [ ] Confirm intended resolved-path behavior and actual impact with synthetic reproduction; preserve legitimate OS and user-selected directory aliases (including macOS /tmp). Do not prohibit every parent symlink indiscriminately.
- [ ] Correct demonstrated unsafe output behavior only; retain exclusive creation, private permissions, input-tree exclusion, no overwrite and existing report capacity.
- [ ] Disposition the concurrent-mutation/TOCTOU finding against the documented stable-input contract. Implement only justified additional hardening; otherwise clarify residual limitations. No broad filesystem redesign.
- [ ] Run relevant safety, normal-mode, capacity, browser and distribution regression tests; review and obtain explicit release approval. Integrate the accepted disposition into #12 before final 0.3.0 review.

### 0.3.0 — Explicitly selected comparison views

Tracked by [#16](https://github.com/git-ksk/aws-auto-inventory/issues/16), [PR #12](https://github.com/git-ksk/aws-auto-inventory/pull/12), [milestone](https://github.com/git-ksk/aws-auto-inventory/milestone/2). Initial implementation is on the PR, not main.

- [x] Initial explicit source/subtree comparison, user-labeled columns and parameter paths. Preserve typed/lexical equality, array order, missing vs null/empty, unavailable sources and complete source JSON. No guessed identity or deletion.
- [x] Integrated 0.2.1; initial independent static review identified common path-safety findings (moved to #15) and comparison-source provenance clarity (#16). Integrated CI passed at aa2a02f; independent acceptance remains pending.
- [ ] Explicitly present path-derived account (unknown if not established), region, service, API/metadata, snapshot and pointer. Do not claim authenticated collection provenance or introduce resource matching.
- [ ] Incorporate the accepted 0.2.2 changes/disposition, test comparison and existing report behavior, then complete limited independent re-review, final CI and explicit merge/release approval.

### 0.4.0 — Sharing and audit support (subject to demonstrated need)

- [ ] Evaluate explicit masking rules and separate shareable reports; masking must cover all displayed/searchable/copied/printed/embedded data. Never claim automatic masking guarantees disclosure safety.
- [ ] Evaluate output-scope controls with explicit selection and clear completeness caveats.

### 1.0.0 — Stability milestone

- [ ] Reassess based on demonstrated adoption, actual supported-environment evidence, compatibility, security, performance and maintenance readiness.

Excel output, mandatory per-service renderers, inferred resource relationships, automatic architecture diagrams, AI and hosted services are not in these milestones. Avoid feature expansion without approval. Each milestone requires a scoped implementation design, regression tests, review and explicit release authorization.

Collection and CloudShell operation remain independent of the renderer milestones. The separately deferred Inventory-first IaC vision is tracked in [PR #11](https://github.com/git-ksk/aws-auto-inventory/pull/11); it is not implementation authorization or a release commitment.
