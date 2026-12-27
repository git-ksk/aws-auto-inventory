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

## Next product milestones (revised 2026-12-13 JST)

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

### 0.2.2 — Path safety, input coverage and report reliability

Three stacked implementation PRs completed against the released renderer: #28, #29 and #30. All nine issues have passing scoped and integrated independent reviews and CI. Integrated PR #31 merged; [report-v0.2.2](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.2) published and verified on 2026-12-12 JST. The [0.2.2 milestone](https://github.com/git-ksk/aws-auto-inventory/milestone/1) tracks nine issues. Verify each PR with synthetic regressions before proceeding.

#### 1. Filesystem safety and compatibility (highest priority)

- [x] [#15](https://github.com/git-ksk/aws-auto-inventory/issues/15) Verify resolved paths and preserve ordinary aliases such as macOS /tmp. Keep output exclusive, private on POSIX and outside the input tree. Test the stable-input assumption and document residual risks. Limit changes to demonstrated problems.

#### 2. Input coverage and parsing efficiency

- [x] [#22](https://github.com/git-ksk/aws-auto-inventory/issues/22) High priority. Count mixed-case JSON extensions and diagnose unsupported spellings with the original path. Preserve file limits and ignore non-JSON logs.
- [x] [#23](https://github.com/git-ksk/aws-auto-inventory/issues/23) High priority. Indicate when Organizations metadata is the only input. Distinguish this from invalid results and valid empty arrays, including in print and without JavaScript. Preserve exit semantics unless separately approved. Do not infer a failed scan or absent resources.
- [x] [#27](https://github.com/git-ksk/aws-auto-inventory/issues/27) Skip the second parse when a tree cannot fit the node budget. Test 256 and 257 nodes, remaining report capacity and later eligible files. Preserve canonical HTML and lazy browsing. Measure parse counts, time and peak memory without retaining every parsed input.

#### 3. Print, copy, search, on-demand browsing and narrow screens

- [x] [#18](https://github.com/git-ksk/aws-auto-inventory/issues/18) High priority. Keep distinct search whitespace visible in printed scope, including scoped compact output.
- [x] [#19](https://github.com/git-ksk/aws-auto-inventory/issues/19) High priority. Distinguish clipboard success from manual selection after retries and delayed responses. Keep the action accessible.
- [x] [#21](https://github.com/git-ksk/aws-auto-inventory/issues/21) Medium priority. Match stable report data and diagnostics in compact search. Copying must leave the filtered and printed subset unchanged.
- [x] [#25](https://github.com/git-ksk/aws-auto-inventory/issues/25) Medium priority. Preserve the current page and expanded branches when another file exceeds the index limit. Test a failed switch followed by a valid switch, retaining one active tree and all display limits.
- [x] [#20](https://github.com/git-ksk/aws-auto-inventory/issues/20) Medium priority. Bound indentation for deep prebuilt and on-demand views on narrow screens. If this requires a redesign, review scope and record any deferral before release.

#### Release checks

- [x] Verify normal reports, supported Python versions, exact legacy capacity, offline Chromium and WebKit in both languages, print, no-JS, scale and archive regressions. Record evidence and limitations.
- [x] Complete CI, applicable independent security and compatibility review, and explicit merge and release approval.
- [ ] Integrate the accepted changes into [PR #12](https://github.com/git-ksk/aws-auto-inventory/pull/12) before final comparison review.

### 0.2.3 — Public synthetic HTML demo

Tracked by [#33](https://github.com/git-ksk/aws-auto-inventory/issues/33) and [milestone 3](https://github.com/git-ksk/aws-auto-inventory/milestone/3). Before comparison 0.3.0; no renderer behavior expansion.

- [x] Deterministic fictional single-account and Organizations reports, English/Japanese, explicit public-demo disclaimers and version provenance.
- [x] Verify exact static-file allowlist, reproducibility, value fidelity, both browsers, narrow viewports, no-JS, print and offline operation. Never accept real inventory as a publication input.
- [x] Publish reviewed output only on a dedicated static GitHub Pages branch after approval; verify public HTTPS content and add README links. No custom privileged workflow, live AWS or new runtime dependencies.
- [x] Complete release acceptance and publication. [Release report-v0.2.3](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.3); [verified live demo](https://git-ksk.github.io/aws-auto-inventory/).
- [ ] Carry changes into comparison branch without expanding comparison scope.

### 0.2.4 — Document-first configuration parameter sheets

Tracked by [#36](https://github.com/git-ksk/aws-auto-inventory/issues/36) and [milestone 4](https://github.com/git-ksk/aws-auto-inventory/milestone/4). The primary deliverable is a readable, manageable configuration reference, not a JSON browser. Comparison remains separate.

- [x] Resource/record-first headings and readable parameter/value tables. Separate overview/list and detail; use optional exact API/path-based identifiers and labels without inferring identity, state, or missing fields. Preserve unknown shapes and all canonical values.
- [x] Navigation by account, region, service, resource type and observed record; distinguish unknown account and global-service collection region. Keep navigation/filter/search usable with many resources. Search displayed friendly labels as well as canonical keys, values and provenance; make file-level selection scope explicit.
- [x] Reduce repeated JSON paths and container scaffolding in the default view; retain exact path/key and literal type in an accessible technical detail mode. Long values, labels, arrays, empty/null/false and duplicate IDs must remain distinguishable. Clear localized no-results and reset state.
- [x] Bounded, paginated/tabular resource lists for recognized common larger API arrays and homogeneous scalar arrays from unknown APIs (including the 65-volume demo and nested EC2 records within the budget). Avoid making full raw JSON the routine initial display; keep explicit exceptional raw fallback and existing input/output limits, offline behavior and canonical copy.
- [x] Printed/PDF parameter sheets and complete compact matrices with visible source/selection scope, repeat table headers, sensible page breaks and explicit complete-raw fallback for unsupported entries; allow detailed print as an alternative. Verify actual generated PDF page layout, not only print CSS visibility; preserve no-JS data access.
- [x] Consolidate optional operation presentation definitions, bounded record plans and shared exact-path traversal. Explicit semantic search regions; preserve standalone packaging, source fidelity and existing capacity.
- [x] Scoped visual and functional acceptance: targeted desktop/mobile screenshots and full three-page EBS matrix inspection, bilingual single/Organizations CI on both engines, synthetic fidelity/security/budget/scale/archive tests. Maintainer explicitly accepted assistant review in place of independent review for this candidate; visual coverage is sampled, not exhaustive. See [acceptance record](https://github.com/git-ksk/aws-auto-inventory/pull/37#issuecomment-7644033423).

- [x] Publish [report-v0.2.4](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.4) and update [fictional public demo](https://git-ksk.github.io/aws-auto-inventory/); download/verify exact public bytes and SHA-256; post-merge CI passed.

### 0.2.5 — Service-aware configuration sheets

Tracked by [#39](https://github.com/git-ksk/aws-auto-inventory/issues/39) and [milestone 5](https://github.com/git-ksk/aws-auto-inventory/milestone/5). Design/acceptance contract: [SERVICE_VIEWS.md](SERVICE_VIEWS.md). The 0.2.4 generic renderer remains the complete fallback; optimize the reader's actual tasks, not the number of translated keys.

- [x] Decide product direction and freeze initial six-API scope.
- [x] Review and refine exact-path, fidelity, transactional capacity and shared-renderer invariants.
- [x] Integrate full-envelope and selected-array adapters, exact source paths and residual nodes; unsupported shapes fall back.
- [x] Integrate reusable declarative sections and nested column groups; retain complete residuals, on-demand generic browsing and raw access; synthetic future-operation regression.
- [x] Implement six profiles and deterministic fictional fixtures; no inferred topology.
- [x] AWS semantic contract across all six APIs; official-source review, directional and path-scoped vocabulary, exact missingness and future-field tests; apply the same gate to later profiles.
- [x] Functional, capacity, security and compatibility gates on exact fd1eccce (CI 48945313937); independent limited re-review ACCEPT, all five original findings closed. Same-input task comparison (48/48 per version) and sampled PC/mobile/actual A4 review complete; mixed-service baseline comparison recorded in ACCEPTANCE.md. Some redundant labels and whitespace remain as non-blocking polish.
- [x] Final documentation-candidate CI (48946106926), explicit release approval, merge #40, verified [standalone ZIP](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.5) and [public synthetic demo](https://git-ksk.github.io/aws-auto-inventory/); no new workflow or runtime dependency.

After the released 0.2.6 design-document milestone, follow 0.2.7 navigation and optional multi-page output with 0.2.8 readability improvements before integrating the accepted base into comparison PR #12 for 0.3.0. Prioritize further optional profiles (RDS, S3, IAM, Lambda, ELB, gateways/ENIs) according to observed use and coverage; no commitment to every AWS API. Cross-file topology and inferred network semantics are not part of this milestone.

### 0.2.6 — Resource-oriented AWS configuration design document

Tracked by [#42](https://github.com/git-ksk/aws-auto-inventory/issues/42)
and [milestone 6](https://github.com/git-ksk/aws-auto-inventory/milestone/6).
Astra Medium plan and frozen design: [DESIGN_DOCUMENT.md](DESIGN_DOCUMENT.md).
Deepen six existing profiles; retain 0.2.5 and generic fallback contracts.

- [x] Freeze hierarchy, bounded navigation, resource identity/Name policy, table contracts, scope and objective acceptance.
- [x] Implement declarative document taxonomy and shared resource-first headings; exact shape/heading regressions pass locally, hosted integrated CI pending.
- [x] Integrate account/region/domain/resource-kind navigation and direct record links with transactional budget and generic fallback. Astra limited re-review closed both findings; exact hosted CI 48980367560 passed.
- [x] Refine VPC/subnet, route/SG, EC2/EBS design tables and supplemental provenance. All six implemented; scoped independent reviews and exact CI through 4c8efff passed.
- [x] Compare same-input 0.2.5 task results, screenshots, sampled A4 PDF and performance; final job 182 passed 48/48 per version, 224/224 expected values and 104→48 navigation actions. Final independent static ACCEPT; exact product/test CI 49046419983 PASS (b23b6d4).
- [x] Explicit merge/release approval, archive/demo publication and merged feature-branch cleanup. Report-v0.2.6 released; public demo bytes verified.
- [ ] Integrate accepted base through 0.2.8 into PR #12 as separate 0.3.0 work.

### 0.2.7 — Overview-first navigation and optional multi-page design document

Tracked by [#45](https://github.com/git-ksk/aws-auto-inventory/issues/45) and
[milestone 7](https://github.com/git-ksk/aws-auto-inventory/milestone/7).
Prioritize whole-document discoverability over adding new resource profiles.
The existing single-HTML CLI and default output remain supported.
Frozen contract: [DESIGN_DOCUMENT_027.md](DESIGN_DOCUMENT_027.md) (Astra Medium revised design, separate assistant review, maintainer-directed freeze).

- [x] WP1: freeze architecture, taxonomy and acceptance against released 0.2.6, including page partition, bounded index, generated safe filenames/relative links, output-directory safety, failure behavior, search/print scope and aggregate resource limits. Implementation-side security/compatibility and final independent review passed.
- [x] WP2: implement the frozen shared, bilingual design taxonomy independent of optional resource profiles and rendering budgets, before the 0.2.7 navigation/partition implementation. Use [AWS services by category](https://docs.aws.amazon.com/whitepapers/latest/aws-overview/amazon-web-services-cloud-platform.html), [AWS documentation categories](https://aws.amazon.com/documentation-overview/) and [EC2 API actions/resources](https://docs.aws.amazon.com/service-authorization/latest/reference/list_ec2.html) as references; adapt them to configuration-design chapters rather than copying product marketing categories. The frozen contract defines 13 stable domains, 10 exact operation mappings and five reviewed default operation pairs; unknown/ambiguous operations remain unclassified.
  - [x] WP2-A implementation: use declarative exact service/operation overrides before reviewed unambiguous service defaults; ambiguous or unknown operations/services stay explicitly unclassified. EC2 API namespace spans VPC/subnets/routes (network), security groups (security), instances (compute) and EBS (storage); never use a catch-all EC2/VPC heading as a design domain. IAM belongs to security/identity, Lambda to compute, S3 to storage and RDS to database, including their generic views. Classify metadata/diagnostics explicitly without inventing resources or counts.
  - [x] WP2-B initial integration: classify all input sources and stable primary groups before view planning, project common groups into the single HTML chapters regardless of profile acceptance, retain the scoped compact classification and exact legacy compact fallback. Add operation-specific observed counts and IAM/S3 scope notes; classification and existing report/demo unit tests passed locally.
  - [x] WP2-C/WP3 implementation (hosted acceptance passed): extract the shared document/view plan and canonical source article renderer; bound optional group source links with residual overview budget and retry the minimal overview before degrading views. Complete the shared rendering/overview integration: use the same account/scan-region/snapshot/domain/kind-or-service hierarchy for specialized and generic entries, including budget/shape fallbacks; group repeated headings within a captured scope, not across distinct scopes. Keep source service/API labels and exact provenance available; distinguish documented global service scope from scan region without relocating or merging captures. No inferred ownership, topology, coverage or identity.
  - [x] Share the taxonomy and grouping plan between single HTML, multi-page index/detail, and fictional demo; preserve generic coverage for new services without mandatory profiles, stable source anchors, resource limits and all canonical data. Test bilingual mixed specialized/generic, generic-only, fallback, unknown/ambiguous services, multiple scopes/snapshots, global-service labels, repeated EC2 namespace, ordering and link integrity; each source belongs to one primary chapter and remains reachable.
- [x] Accept WP3 single-HTML contents at `321ec06`: hosted workflow-policy [run 49056042626](https://github.com/git-ksk/aws-auto-inventory/actions/runs/49056042626) passed both browser engines and existing performance gates.  overview-first layout is implemented, with no sticky/nested scroll trap, native scope disclosures (at most eight initially open), grouped source links, complete diagnostic links and filter synchronization. Confirm hosted Chromium/WebKit mobile/desktop geometry, keyboard/no-JS, and regressions; do not claim acceptance before CI.
- [x] WP4 implementation (acceptance passed): optional static multi-page output through the shared renderer, exclusive `--output-dir`, per-group pages, generated local links, shared aggregate view/output budgets, exclusive private files, staged atomic no-replace index publication, no payload duplication. Local multi-page safety/fidelity tests and browser test source added. Original scope: top-level index, resource-kind lists and detail, breadcrumbs and return links, generic/diagnostic pages. Group by captured scope; decide granularity using evidence, not one file per individual resource by default. Preserve exact source paths, typed values, duplicate identity isolation, copy and fallback. No server, file:// fetch, new runtime dependencies or AWS calls. Explicit page-local versus cross-page search and print scope; retain single HTML for complete report printing. No silent omissions or partitioning around existing aggregate safety limits.
- [x] WP4 acceptance: hosted multi-page browser tests passed at d9ac84f (run 49056701273); expanded performance/relative gates, exact boundaries and independent implementation security/compatibility review.
- [x] WP5 implementation (acceptance passed): use the same product output mode for the fictional public demo. Retain existing single-report URLs, English/Japanese and single/Organizations choices. Fixed synthetic input and verified static allowlist only; update distribution/usage docs. Separate authorized publication completed.
- [x] WP5 acceptance: exact 90-file allowlist, byte equality and SHA-256 record, both CLI forms on Python 3.9 and runner Python; publication was separately authorized and verified.
- [x] WP6: compare same synthetic input against 0.2.6 (prior exact-head run 49059429206 passed 480 cases/32 PDFs/three performance gates; independent final review HOLD at 1f8c654, three blockers, three non-blockers and two enhancements; remediation adds mandatory byte reservation, actual boundaries, anchor/viewport and 36 PDF checks, candidate digest comparison, and multi-page lazy timing; exact-head CI and limited re-review passed): six kinds, both layouts/languages/engines/widths; keyboard/no-JS, clear whole overview, exact typed leaf/path coverage across pages, source/selection scope, relative-link integrity, duplicate IDs, hostile paths, metadata-only, generic fallback and large-list cases. Measure generation time, memory and output size against predeclared limits; sample actual A4 PDFs. Preserve existing single-HTML capacity, full CI and security gates; independent review and explicit release approval.

- [x] Publication: PR #47 merged with identical accepted tree at `a264054`; report-v0.2.7 ZIP and checksum published, both Python interpreters verified, all 90 HTTPS demo file hashes matched, feature and planning branches cleaned. See ACCEPTANCE.md.

No new resource profiles, inference, comparison expansion or hosted service
in this milestone. Cross-page full-text search and automatic complete-export
are deferred; single HTML remains the complete-report path. Implement WP2–WP6
against the frozen contract; no merge or release without explicit approval.

### 0.2.8 — Readability and navigation

[Milestone 8](https://github.com/git-ksk/aws-auto-inventory/milestone/8) tracks the 36 observations in [#65](https://github.com/git-ksk/aws-auto-inventory/issues/65). Released on 2026-12-28 JST. Comparison work remains separate.

- Search, record selection and output scope (#51, #52)
- First viewport, account context, split pages and single records (#53, #54, #55, #56)
- Explicit references, field hierarchy, literal distinctions and verified units (#57, #58, #59, #60)
- Narrow tables, A4 output, provenance and visual focus (#61, #62, #63, #64)
- [x] Reviewed #65, resolved the independent review finding, verified PR and main CI, merged #66 and published report-v0.2.8 with explicit approval. Verified the archive and all 90 public demo files. See ACCEPTANCE.md.

### 0.3.0 — Explicitly selected comparison views

The [0.3.0 milestone](https://github.com/git-ksk/aws-auto-inventory/milestone/2) tracks three open issues for [comparison PR #12](https://github.com/git-ksk/aws-auto-inventory/pull/12).

- [x] Initial explicit source/subtree comparison, user-labeled columns and parameter paths. Preserve typed/lexical equality, array order, missing vs null/empty, unavailable sources and complete source JSON. No guessed identity or deletion.
- [x] Integrated 0.2.1; initial independent static review identified common path-safety findings (moved to #15) and comparison-source provenance clarity (#16). Integrated CI passed at aa2a02f; independent acceptance remains pending.
- [ ] [#16](https://github.com/git-ksk/aws-auto-inventory/issues/16) Explicitly present path-derived account (unknown if not established), region, service, API/metadata, snapshot and pointer. Do not claim authenticated collection provenance or introduce resource matching.
- [ ] [#24](https://github.com/git-ksk/aws-auto-inventory/issues/24) High priority. Keep each column visibly linked to its source even when labels differ only in whitespace. Preserve the original labels and verify both languages on screen and in print without JavaScript.
- [ ] [#26](https://github.com/git-ksk/aws-auto-inventory/issues/26) Read and parse each identical validated source once per comparison. Resolve pointers independently and preserve column order, diagnostics, source visibility, path checks and per-column byte accounting. Measure reads, parses, time and peak memory for repeated and distinct sources.
- [ ] Incorporate all accepted 0.2.x changes through planned 0.2.8, test comparison and existing report behavior, then complete usability acceptance, limited independent re-review, final CI and explicit merge/release approval.

### 0.4.0 — Sharing and audit support (subject to demonstrated need)

- [ ] Evaluate explicit masking rules and separate shareable reports; masking must cover all displayed/searchable/copied/printed/embedded data. Never claim automatic masking guarantees disclosure safety.
- [ ] Evaluate output-scope controls with explicit selection and clear completeness caveats.

### 1.0.0 — Stability milestone

- [ ] Reassess based on demonstrated adoption, actual supported-environment evidence, compatibility, security, performance and maintenance readiness.

Excel output, mandatory per-service renderers, inferred resource relationships, automatic architecture diagrams, AI and hosted services are not in these milestones. Optional service-aware views are additive under SERVICE_VIEWS.md. Avoid feature expansion without approval. Each milestone requires a scoped implementation design, regression tests, review and explicit release authorization.

Collection and CloudShell operation remain independent of the renderer milestones. The separately deferred Inventory-first IaC vision is tracked in [PR #11](https://github.com/git-ksk/aws-auto-inventory/pull/11); it is not implementation authorization or a release commitment.
