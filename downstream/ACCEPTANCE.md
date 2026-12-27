# Initial offline HTML report acceptance evidence

Scope frozen: offline renderer for captured AWS Auto Inventory JSON, no new collector, third-party runtime package, live AWS call, service hosting, AI, Excel or architecture generation. This is implementation-side evidence, not an independent review or release authorization.

## Evidence

- Upstream baseline c456f64255d55501ebad70bd8942590440d0826c; scan.py and organization_scanner.py unchanged.
- Feature PR #5; pre-documentation code/test commit 1dc3079; GitHub Actions run 48820212198 passed unit tests, Moto integration and Chromium/WebKit E2E, including native Chromium clipboard and PDF generation. Local unit suite 15 tests, Moto 2 scenarios, 39 JSON files compared; renderer 12 tests passed on Python 3.9 and 3.13, also included in Python 3.14 unit suite. See USAGE.md, integration/README.md, browser/README.md.
- Representative performance run: 1,000 files / 20,000 synthetic records, 1.062 s generation, maximum 1.623 s initial browser load, 0.105 s search, 1.507 s reset, approximately 126 MiB Python peak RSS. All predefined gates passed; not a maximum-scale or hardware guarantee. See browser/PERFORMANCE.md.
- Repository controls, test-only dependency audit and historical scan findings: see SECURITY.md. No actual AWS environment was accessed.

## Remaining acceptance gates

1. Independent reviewer: inspect data fidelity, input/path boundaries, local-file CSP and browser tests, diagnostics, dependency/execution scope and release packaging. Review current commit and latest CI; no new feature requests in this acceptance.
2. Upstream legacy suite cannot collect against the current Moto version; downstream integration passed. Independent reviewer must evaluate this coverage limitation. Do not modify upstream collector or legacy tests merely to satisfy the fork.
3. All five inherited historical candidates were dispositioned as credential-leak false positives by field semantics and public collection context. See SECURITY.md. No live credential validation, public disclosure or upstream-history rewrite.
4. Actual CloudShell execution has not been tested. The synthetic offline sample can be used for a no-AWS-call smoke test in an already authorized CloudShell environment, but live collection, its permissions, billing and actual scanner dependency set are separate, unaccepted gates. Do not provision an AWS account or run AWS APIs merely for this review without explicit approval.
5. Upstream maintenance PR #6 merged (66242ad); read-only watch activated and on-demand run 48822354031 passed. Disposable Git integration tests cover changed upstream, draft proposal, unchanged main, policy rejection and existing branch protection. First scheduled run and real changed-upstream GitHub PR are not yet exercised. The combined branch after main integration passed 24 local unit tests; verify the latest combined CI before acceptance.
6. No release or merge of the feature is approved by this document. Obtain independent acceptance, resolve applicable blockers, and then obtain explicit release approval. Do not claim combined scanner/CloudShell support or a vulnerability-free fork before the respective gates pass.

## Independent implementation review and remediation (2026-12-12)

A separate read-only Codex review of an exported current-source subset at 35995bd identified two release-blocking resource-boundary gaps: unlimited traversal of non-JSON entries/directories, and a rendered-text limit that did not cover complete HTML bytes. The reviewer supported offline-only scope in principle, not release authorization; its sandbox could not create temporary directories for tests. The implementation now bounds all enumerated tree entries and depth, and enforces the complete UTF-8 HTML size before creating the output. Three new regression tests cover entry count, depth and exact HTML byte boundaries. Local combined suite passed 27/27. Independent limited re-review of 617700b passed both prior blockers with no new material blocker in the affected scope; review was read-only and did not execute tests. Final code CI run 48823825165 passed all jobs.

The first post-fix performance run exceeded the existing Chromium search-reset threshold while the host was heavily loaded. No threshold was relaxed. Search now skips unnecessary text matching for an empty query and avoids redundant visibility writes. Repeated benchmark passed all original thresholds: generation 1,049 ms, Chromium open/search/reset 1,931/128/1,558 ms, WebKit 1,591/90/858 ms, Python peak RSS 131,710,976 bytes. This is one successful rerun, not a guarantee under concurrent host load. See browser/PERFORMANCE.md.

## Standalone packaging check (2026-12-12)

A temporary ZIP archive of 617700b was built with only LICENSE, NOTICE, downstream/report.py, downstream/USAGE.md and the two fictional example JSON files (six files; 13,269 bytes). The unpacked standalone CLI was exercised using isolated Python 3.9.6, 3.13.15 and 3.14.8 with an empty temporary home and credential paths. Each run generated the expected two sample entries and owner-only output permissions. The archive contains no Git history, upstream collector, root dependency manifests or test dependencies. It was removed after testing and was not published. For a future approved offline release, distribute this explicit allowlist, not the complete repository as the supported runtime. Rebuild at the approved release commit and repeat the archive smoke tests.

The final code CI and independent limited re-review are complete. The five historical scan candidates were resolved by field-context review. Actual CloudShell smoke execution and combined live scanner acceptance remain unverified; no release authorization is implied.

## Initial release candidate scope

Candidate version 0.1.0 is limited to the standalone offline renderer archive, not the upstream collector or a CloudShell-certified integrated workflow. The previous upstream suite collection failure is retained as a known limitation; the standalone archive does not install or execute the collector. The 53 inherited manifest alerts remain visible, outside this archive's runtime dependency path. CloudShell smoke execution remains open as a platform-specific verification; no CloudShell support or live scan safety claim is made in this candidate. The broader CloudShell workflow goal is unchanged. Final candidate CI and explicit merge/release authorization are still required.

## CI hardening before initial release

Mandatory CI checks now cover policy mutations (including the seven previously undetected changes), test discovery counts and skips, exact standalone archive generation/validation, minimum supported Python compatibility and locked test dependency advisory checks. Local combined suite passed 34/34, renderer tests on Python 3.9.6 passed 15/15, OSV reported 0 matches across 24 locked test packages, and the exact six-file archive was built reproducibly and smoke-tested with Python 3.9 and 3.14. GitHub runner verification of the new steps is still required. Existing performance measurements remain separate; no performance threshold was relaxed. See SECURITY.md for the CI trust boundary.

## Release record

User-authorized PR #5 merged at 094e78a9b05bc26ecec31aca77b0c67373c27b65; the merge tree equals the reviewed feature commit 80ad78c. Main CI 48829630588 passed all steps. Standalone six-file ZIP rebuilt from the merged commit and verified on Python 3.9.6, 3.13.15 and 3.14.8. Release report-v0.1.0 published 2026-12-12 JST. Public ZIP downloaded and SHA-256 verified against the published checksum; extracted sample smoke passed. ZIP SHA-256: 6d03b036a747b591a9e93d5805078e0255990526aef87175cc22fd3b9c5e8d24. The tag is fixed at the release commit; subsequent documentation changes do not change that artifact. CloudShell and integrated live collection remain unverified.

## 0.2.0 structured presentation acceptance

PR #9, feature commit 58ee081378c7cddc30d0eb61c03b62b5ff1fce93. Local 39/39 unit tests, Python 3.9 renderer 20/20, Chromium and WebKit E2E, both predefined local scale fixtures passed (see browser/PERFORMANCE.md). GitHub Actions run 48834809100 passed every step including OSV audit, standalone archive, pinned Python 3.9.25, Moto integration and both browser engines. Independent read-only Codex review of the complete tracked downstream source, workflows and unchanged collector found no concrete blocker within the structured-view scope. The reviewer did not execute tests; local/CI runs provide that evidence. Raw fallback is explicit and complete; the 20,000-record fixture largely exercises fallback rather than structured rendering, while the 200-file fixture exercises all structured views. No upstream collection changes, new runtime dependencies or live AWS calls. Version and release documentation finalization only after this reviewed commit; final CI and explicit publication approval remain required.

### Additional acceptance remediation

The initial versioned candidate CI 48835666438 passed; supplementary usability/compatibility checks identified three gaps. At 24x5 or 30x6 the optional table consumed the tree budget; fixed by transactional table rollback. EC2-shaped synthetic 10/20-instance files fell back entirely to JSON; added bounded on-demand lexical browsing, with 10/20/65-instance browser fixtures, exact large numeric literals, first/last page, one active tree, row and indexed value limits, hostile content, raw copy fallback and printing verified in both engines. At the same simulated released 0.1.0 byte boundary, old renderer 4463/4628 bytes (en/ja) and compact path 4460/4593 bytes; both fit, with explicit fallback notice and unchanged 128 MiB bound. Two additional unit tests, updated exact boundary tests, local browser and unchanged performance gates passed. Initial test failures during development were test byte/character and async/dynamic locator errors; corrected and rerun. Real CloudShell, physical printing, native WebKit clipboard success and browser RSS remain unverified. Remediated exact-commit CI and limited independent review are pending.

### 0.2.0 release record

Independent limited review at 2904bd986467b005a09b30a828dd540bc29aabce passed with no material blockers in the reviewed scope. Reviewer was read-only and did not execute tests; separate local and CI evidence applies. Final CI 48839694787 attempt 1 was cancelled during abnormally slow Ubuntu dependency downloads before browser testing, not due to a product test failure. Attempt 2 at the identical head and workflow passed every step (1m48s). User-authorized PR #9 merged at 07b5fa4e9970176ca141f255840b8ec48072db6a; its tree exactly matches the reviewed head. Main run 48844738218 was initiated separately. Release was published after successful candidate CI and verified merge-tree equality, without waiting for the redundant main run. The standalone six-file ZIP was rebuilt from the merged commit and smoke-tested on Python 3.9.6, 3.13.15 and 3.14.8. Public report-v0.2.0 ZIP and checksum downloaded without authentication, digest checked, extracted sample verified. ZIP: 18,006 bytes; SHA-256 16726bb65e5f67f9f5f962bb7e1978f3ee2fa6d13b6b911b0120029b18bda420. Release published 2026-12-12 JST; tag fixed at the merged commit. Documentation reconciliation does not change published assets. CloudShell and integrated live collection remain unverified.

### 0.2.1 focused corrective candidate

Rechecked the published tags using synthetic data, not real AWS inventory. 0.2.0 accepted a dense numeric array of 8,388,607 input bytes and used 711,655,424 bytes peak process RSS (3.211 s), despite the 16 MiB per-file byte cap. It completed normally; OOM was not reproduced. 0.1.0 shares the same parse/format code and exhibited similar density scaling at smaller sizes. This is a resource robustness risk, not evidence of remote exploitability or corrupted output. The pre-parse structural punctuation budget (1,000,000 outside strings per file) now explicitly rejects over-budget files with a diagnostic and exit 2. This is an intentional compatibility restriction for extremely dense otherwise valid input. Other files remain visible; no truncation. Actual threshold test: 999,999 scalar array elements accepted (190,988,288 bytes RSS); 1,000,000 rejected (28,442,624 bytes RSS); same 8 MiB input rejected (32,964,608 bytes RSS, 0.169 s). This is bounded rejection, not faster rendering of the same data. It is not a universal peak-memory guarantee. Failed HTML render attempts release tracebacks before retrying.

Both released versions printed one filtered card but showed only total input count two and hid active filters. This is a scope/provenance clarity gap, not data loss. Candidate shows displayed/total files, visible diagnostics, active search and filter values with textContent; complete JSON print unchanged. A scope-capable compact view is tried before the exact legacy capacity fallback, which warns of filtered printing without the summary. Existing 0.1.0 simulated output capacity tests pass. Initial English fallback warning exceeded the legacy byte fixture by one byte; shortened and reran. Local Chromium/WebKit tests for normal and scoped compact print passed, hostile search text remained text. Physical printing, near-128 MiB browser responsiveness and browser RSS remain unverified; no evidence justifying speculative browser changes or a lower HTML cap.

Local 44 downstream tests and 25 Python 3.9 renderer tests passed; both browser engines passed. Scale gates on Mac arm64/16 GiB: baseline 1,000 files/20,000 records generated in 2,680 ms, 13,972,194 output bytes, peak Python RSS 133,480,448 bytes; Chromium open/search/reset/lazy 1,792/84/1,532/626 ms, WebKit 1,370/103/878/143 ms. Structured 200 files/4,000 parameters generated in 129 ms, 840,719 output bytes, peak RSS 30,834,688 bytes; Chromium open/search/reset 96/42/69 ms, WebKit 220/47/161 ms. All existing gates passed. No actual AWS access, new dependencies, collector changes or comparison feature changes. Focused maintainer self-review (explicitly accepted for this small patch by the user, not independent acceptance) and final CI are required before merge/release.

Focused self-review: CI 48852684352 passed all steps at 3c91f03. A deterministic additional 2,000-case randomized comparison of the structural punctuation guard against an independent recursive count passed at exact and one-below limits (including escaped quotes, backslashes, Unicode and mixed types). No new material defect found. English final compact warning was two bytes larger than the released 0.2.0 compact representation; shortened it and strengthened the exact boundary test against 0.2.0 rather than 0.1.0. Japanese remained within the old bound. This is a scoped maintainer review, not a relaxation of the general independent review policy. Final amended head CI and explicit merge/release approval remain pending.

### 0.2.1 release record

Final amended-head CI 48901459336 at 9e85ca10a0c8a5be3772b27bca32e90f44853f7a passed all steps. User explicitly authorized merge and release. PR #13 merged at d1696942851a5ae108dd05fd082bacc8439e57a6; verified identical reviewed tree. The public six-file ZIP rebuilt from that merged commit passed smoke tests on Python 3.14.8 and 3.9.6, and anonymous download/checksum and extracted sample verification passed. ZIP size 19,178 bytes, SHA-256 480abb41003c5103f75a98c4e7acb8cf09f53bf28bdfb8d26990e5a6a63d8f31. Published 2026-12-12 08:56:37 JST; tag remains fixed. As in 0.2.0, publication followed passing candidate CI and exact tree equality without waiting for the redundant main run 48901945361, which was still running at publication. Local main synchronized, merged feature branch deleted locally and remotely. This bookkeeping changes no published assets. Comparison PR #12 remains separate and must incorporate this release before acceptance.


### 0.2.2 maintenance stage 2 — candidate evidence (#22, #23, #27)

Stacked on the independently re-reviewed path-safety candidate 18efba89 (CI 48909406856 passed). Mixed-case JSON extension candidates are counted and diagnosed, not silently skipped or parsed as a supported layout. Recognized metadata-only organization snapshots display a localized coverage caveat in all three report modes, including static/print display, without changing the existing exit contract. An invalid API file is not metadata-only and a valid empty API array remains an API result. The formatter records a bounded value-node count without retaining the parsed tree; entries that cannot fit the remaining tree-node budget skip the second parse. Optional table rollback, lazy eligibility, raw values and ordering are unchanged.

Local Python 3.14 and 3.9 renderer tests: 33/33 each; offline Chromium and WebKit E2E passed including metadata-only normal/scoped/legacy outputs, both languages, JS disabled and print media. Case variants and exact 256/257 and remaining aggregate node budgets tested. Existing exact legacy capacity tests passed; metadata-only compact notice replaces the warning without increasing its byte length. Actual physical printing is not tested.

Synthetic 300 files × 2,000 values; three alternating baseline/candidate runs (Mac arm64, 16 GiB): parse calls 600 -> 300; baseline 1,038/1,049/1,032 ms; candidate 540/538/543 ms. Output identical in all six runs, 4,670,859 bytes, SHA-256 a3a6657bc91e79c08a8fdf9e0d8aea6e7d2ce14ceeba4b9a35d294d2a74b5153. Peak Python RSS baseline 51,363,840/51,347,456/51,331,072 bytes; candidate 51,052,544/51,019,776/51,036,160. Representative benchmark gates also passed: baseline 1,000 files/20,000 records 1,254 ms, 13,972,194 bytes, RSS 130,433,024 bytes; Chromium open/search/reset/lazy 1,705/87/1,555/389 ms, WebKit 1,388/101/887/123 ms. Structured 200 files/4,000 parameters 130 ms, 840,719 bytes, RSS 30,965,760; Chromium 97/42/82 ms, WebKit 223/49/159 ms. These are local synthetic measurements, not universal performance guarantees. No live AWS or new dependencies. Final candidate CI and acceptance remain pending.


### 0.2.2 maintenance stage 3 — candidate evidence (#18, #19, #20, #21, #25)

Stacked on f6fe093, stage 2 independently re-reviewed by GPT-6.3 Astra and exact-head CI 48911350971 passed. Printed search scope preserves whitespace in normal/scoped compact mode; the final legacy fallback still warns that printing may be filtered. Shared copy handler preserves the action label, clears stale success, serializes writes (all copy controls disabled while pending), and provides localized manual-selection feedback. Compact searches use only stable card content, excluding copy controls. On-demand indexing validates a candidate before closing the current tree; a failed candidate stays raw with a notice and no retry button. One mounted tree remains enforced; candidate and active bounded indexes may coexist transiently. Mobile nested spacing is bounded. Compact CSS is deliberately simplified to preserve the previous output-byte boundary.

Local Python 3.14 and 3.9 renderer tests 34/34 each, workflow policy passed. Offline Chromium/WebKit E2E in both languages: distinct whitespace scopes, successful and failed clipboard retries, serialized delayed writes, stable genuine/absent search matches, failed lazy switch with current page retained, exact index boundary, narrow 390px viewport and 38 nested levels. Existing native Chromium clipboard, PDF generation, no-JS, print, metadata-only, and other regressions passed. WebKit native clipboard success and physical printer output are not independently verified; clipboard failure and deferred-write tests use browser stubs. Exact prior compact byte boundaries (f6fe093) for empty, diagnostic-only, valid-only and mixed reports pass in both languages; final compact output is 2 bytes smaller for empty/diagnostic-only fixtures and 16 bytes smaller for one valid card. Released 0.2.0/0.1.0 boundary fixture still passes.

Mac arm64 16 GiB existing gates unchanged: baseline 1,000 files/20,000 records 1,259 ms, 13,972,614 bytes, peak Python RSS 130,465,792 bytes; Chromium open/search/reset/lazy 1,740/88/1,523/588 ms, WebKit 1,337/96/876/126 ms. Structured 200 files/4,000 parameters 127 ms, 841,139 bytes, RSS 30,949,376 bytes; Chromium 94/41/70 ms, WebKit 217/48/160 ms. All gates passed. Synthetic data only; no live AWS or new runtime dependencies. Independent stage review, exact-head CI, combined release acceptance and explicit merge/release approval remain pending.


### 0.2.2 integrated release record

All nine scoped issues accepted by separate GPT-6.3 Astra integrated static review at c729f4fddbecc47fa10f80610284039b32f932bd; no remaining implementation blocker. Exact-head CI 48913012358 passed (53 downstream tests, 34 renderer tests on minimum Python, archive and offline browser checks). Authorized integrated PR #31 merged into ee16685f14f82494467eab4fbe82207b43f7ea76; merged tree equals the reviewed candidate. The standalone six-file ZIP was rebuilt from the merged commit and verified on Python 3.14.8 and 3.9.6. Published 2026-12-12 10:32 JST as report-v0.2.2; tag target verified. ZIP 20,721 bytes, SHA-256 8015bd32015c1cf1f554737db28ffc027689d78f27fbf4ea218ff5159b981439. Anonymous public downloads of ZIP and checksum verified, archive smoke passed. Merged main CI 48913426364 was initiated; final result not recorded at publication. All nine issues closed and milestone 1 closed. Integration into 0.3.0 remains pending. No live AWS, physical printing or CloudShell verification; documented limits unchanged. No retagging or asset replacement.


### 0.2.3 public synthetic demo release record

Independent GPT-6.3 Astra static review ACCEPT at a1eb7ca3d2281d5a5ac94b75d9d472eb6a76eb11; exact-head CI 48916979833 passed. Four focused demo tests passed on Python 3.14 and 3.9; generated bytes identical across interpreters. Local Pueue heavy job 9 completed Success with Resource Guard preflight, both browser engines passed the four public demo reports and existing offline regressions. Existing renderer fixtures cover no-JS behavior; demo-specific browser checks covered mobile, search, filters, manual copy, print and lazy browsing. Authorized PR #34 merged at 16f0c15203483850ef9d32aaf1891d5e6ed0ce8c, identical reviewed tree. Six-file standalone ZIP verified on Python 3.14.8 and 3.9.6, published 2026-12-12 11:11 JST; 20,721 bytes, SHA-256 128ebb475d68b1512c78c2706764683ea07c1a41352e1fbf2cfc2b3fe11e3a09. Anonymous download and checksum passed.

Dedicated gh-pages root commit f2b697fcc546b8266f48f29a3459d00f1c094ac0 contains exactly eight reviewed static files, no source snapshot files, logs or credentials. GitHub Pages configured from gh-pages root with HTTPS enforced. Actual public HTTPS root, index, all four reports, LICENSE and NOTICE fetched and byte-compared against fresh generation, all identical. No live AWS, new dependencies or custom publishing workflow. Public demo-specific runtime tests were local file://; public HTTPS verification is content retrieval and byte equality, not a separate online browser interaction test. The demo is fictional, not actual scan evidence. Physical print, CloudShell and native WebKit clipboard limitations remain unchanged. Comparison integration pending.


### 0.2.4 document-first candidate (not published)

Initial UI acceptance rejected: full paths cluttered mobile rows, normal 65-volume sample used raw JSON, no resource list/detail or localized search. Second iteration adds sticky chapter/file navigation, bounded record-list/detail for nine exact API shapes, technical path toggle, search of stable labels, explicit reset/no matches, and complete print scope. Generic shape and aggregate limits and legacy capacity remain unchanged. The record list is an observed-source view, not proof of resource count or identity; copy and report filters remain input-file scoped.

Local focused renderer 38/38 on Python 3.14 and 3.9; demo 4/4. Pueue heavy job 33: offline Chromium/WebKit regression passed (before final print CSS/header remediation), including four demos, 65 records paginated 25/25/15, last-record selection, per-list search/no match, all 65 printed despite empty screen list, technical path toggle, Japanese label search and reset. Job 34 passed both predeclared performance gates: baseline 1000 files/20,000 records generation 1,280 ms, output 14,116,527 bytes, peak RSS 130,859,008 bytes; Chromium open/search/reset/lazy 1766/70/1550/595 ms; WebKit 1407/91/914/111 ms. Structured 200 files/4000 settings: 144 ms, 1,313,249 bytes, RSS 33,128,448; Chromium 258/55/75, WebKit 381/50/218 ms. Jobs 35/36 desktop/mobile screenshot inspection on both engines; first print PDF showed orphaned/fragmented short-record headings, remediated with repeating source headers and keep-together hints. Final Chromium A4 EBS PDF: 22 pages, all 65 identifiers present in extracted text, inspected first/second page rendering. Not every page visually inspected, WebKit print uses CSS emulation only, physical printing unverified. Final exact-head CI and independent review pending; current public demo stays at 0.2.3. No live AWS or new runtime dependencies.

### 0.2.4 further usability remediation (candidate)

CI 48921391485 and 48922227960 and local job 40 failed record selection followed by search. The prior pushState-based correction did not resolve the regression. Ordinary list activation now selects and scrolls locally, without writing URL/history or processing subsequent hashchange events; initial fragment selection and no-JS links remain. Added complete matrices for homogeneous scalar arrays, including eligible unknown APIs without inferred identity, with all literal values and source/ordinal. Dense matrix printing is default only when complete and within the same bounded budget; optional individual sheets retain all details. Added typed-value and shape-limit tests and both print-mode browser assertions. Python focused tests 39/39 on both versions; final browser/scale/PDF and independent acceptance remain pending. Public version remains 0.2.3.

Candidate a29a73c: Pueue job 45 generated actual Chromium A4 PDFs from the same 65-volume input: complete matrix 4 pages, individual sheets 22 pages. All 65 identifier prefixes and suffixes were present in extracted matrix text (line wrapping splits the IDs); first page visually checked. Ordinal column width subsequently adjusted; the final width is not yet visually verified. Job 43 failed the immediate list-search assertion; isolated job 47 confirmed normal search works in the standalone demo, but full lead-in reproduction was blocked by Resource Guard high load. The full regression now waits for the exact expected search status and query without masking a lost query; same-turn dispatch regression remains. Full exact-head browser and performance rerun pending. No acceptance claimed.

CI 48923722790 diagnosed the previous list-search failures: Chromium Organizations English, query 000, 51–65/65 still matched, no browser errors. The record detail text included a repeating print-only source header containing the fictional account ID, so all 65 records matched. Earlier URL-race diagnosis was incomplete. Record search now indexes only record headings and parameter rows; provenance remains searchable globally. Regression covers account-ID-only query, independent second-account list and actual record match in both languages/engines. Final CI pending.


### 0.2.4 internal maintainability refactor (candidate)

Pre-refactor exact candidate a96beb6 passed hosted CI 48924223333, including
all browser/value/PDF checks and both performance fixtures. Chromium A4
matrix/detail pages 3/22. Hosted 20,000-record baseline generation 1,015 ms,
14,119,010 output bytes, peak Python RSS 97,173,504; both browser performance
gates passed. Refactor consolidates optional API definitions into
ResourcePresentation, uses bounded transient RecordPlan/ObservedRecord and a
shared preorder parameter traversal. Search scope uses explicit semantic
markers, excluding print-only provenance and without duplicating source data.
An attempted separate serialized search index was rejected because it reduced
record capacity. The prior synthetic short five-column 250-volume fixture
still fits (520,446 bytes vs 511,946 before, 524,288 cap; 3,257 charged nodes).
A definition-only synthetic wrapper extension verifies original paths, nested
wrapper siblings, empty wrappers, duplicate observed identifiers and exact
numeric literals. Four bilingual demo reports are byte-identical to a96beb6
after removing the intentional semantic markers, script and its CSP hash;
this comparison is not a universal equivalence proof. Focused renderer 41/41
on Python 3.14 and 3.9; demo 4/4; workflow isolation and JS syntax passed.
No local heavyweight tests. Exact amended-head full CI and independent
acceptance remain pending.

Exact refactored candidate 86103ce: hosted CI 48925378862 PASS, 65/65 downstream tests, 41/41 Python 3.9 compatibility, 2/2 Moto integrations, distribution verification, dependency audit and offline Chromium/WebKit suites. Chromium actual A4 dense/detail 3/22 pages; both performance fixtures pass unchanged gates. Baseline generation 1005 ms, 14,118,896 bytes, Python peak RSS 97,230,848 bytes; Chromium open/search/reset 2273/113/1835 ms, WebKit 1446/110/797 ms. Final visual/independent acceptance and explicit release approval remain required.


### 0.2.4 final acceptance and publication

Frozen candidate 4824cc4b2ecd964075b07e3b393b0b8d3e8d9dad passed CI 48926088149.
Maintainer authorized implementing-assistant review in place of independent
review for this release only. ACCEPT, no material blocker or additional
required fix in the frozen offline scope. Four demo reports and 82 synthetic
heterogeneous inputs in both languages preserve canonical lexical JSON and
valid unique fragment targets versus 0.2.3. Targeted visual job 56 completed;
sampled desktop/mobile screenshots and all three pages of the Organizations EBS
A4 matrix inspected, 65 unique IDs exactly once. No exhaustive visual or
physical printer certification. Live AWS and CloudShell remain unverified.

PR #37 merged at 42c26ba6824555c19f2f173272aa07f044c4ea97 with the identical
reviewed tree; main CI 48929789498 passed. Published report-v0.2.4 on
2026-12-12 JST with explicit maintainer authorization. Six-file standalone ZIP
verified on Python 3.14.8 and 3.9.6. ZIP SHA256
d36bb5ef374aceae55a5171c87f0e4f4c91f6944ccc3087ab9a3654855e117fd.
Anonymous release downloads and checksum matched exactly. Fictional eight-file
Pages allowlist updated at 8c2a1f358c561afc16f1812a71a8ca852a33e1f4; Python
3.14/3.9 demo generation was identical, seven publicly served files matched
local bytes. No real inventory or credentials published, no extra workflow.


### 0.2.5 foundation candidate (not published)

Rechecked scope and frozen mixed service benchmark contract in SERVICE_VIEWS.md
and browser/PERFORMANCE.md before implementation. Added immutable section/table
profiles to the operation registry (six operations), bounded service_capture
with exact root/envelope/wrapper paths, complete residual source partition
including structural nodes and continuation tokens, and ordered service_sections
with non-overlapping ownership. Kept 0.2.4 fallback selection unchanged, including
the new route-table definition being invisible to the legacy resolver. Focused
renderer tests 44/44 on Python 3.14 and 3.9, demo 4/4, all four generated demo
reports byte-identical to 0.2.4. These tests validate only the planning model;
nested-table rendering, actual collector-shaped demo expansion, allocation
reservation, integrated view selection and final user-task/scale acceptance
remain pending. No public demo or version change.


### 0.2.5 integrated service-view candidate (not published)

Six optional service-aware profiles now use the shared record/list/section
renderer and nested tables. Legacy allocation is reserved before optional
enhancement, existing complete matrices are retained, and the complete
generic tree is available on demand without duplicating static records.
Actual emitted HTML leaf-path/literal equality verified for synthetic
SG envelope, nested peers, residuals, hostile input, duplicate tags and
continuation token. Forced aggregate-budget boundary preserves later generic
views. Python renderer 46/46 on 3.14 and 3.9; demo 4/4; workflow policy 4/4.
Mixed 96-file fixture produces 48 enhanced and 48 generic static complete
views (1,612,574 bytes, 432 ms local preliminary generation including reading).
Canonical hosted CI now includes the mixed workload without changing limits
or adding a workflow. These preliminary figures are not full browser or RSS
acceptance. Same-input 0.2.4/0.2.5 HTML previews were generated, but targeted
visual Pueue job 75 was stopped before launching browsers by Resource Guard
(exit 75, sustained high load). No bypass. Human visual comparison, actual
PDF inspection, integrated browser results and final acceptance remain
pending. No release or public-demo replacement.

### 0.2.5 semantic cross-review (candidate)

Official API references checked for all six profile operations and guardrails
for later RDS/S3/IAM/Lambda profiles recorded in SERVICE_VIEWS.md. Corrected
direction-specific peer column labels and ambiguous port-only headings via
validated reusable grouped columns. Route destination/target/state/origin
are separate groups, including alternate observed targets. Added scoped
semantic labels for VPC/subnet/EC2/EBS, no inference of public reachability,
effective permissions or defaults. Focused renderer test count 47; both
Python versions passed. Prior exact 166bc56 hosted CI passed, but its actual
visual review was not accepted (PR #40 comment 7645983006). New grouped
columns require fresh CI, responsive layout and actual print/visual
inspection; this is not a release or final acceptance.

### 0.2.5 independent review remediation (candidate)

Addressed Astra Medium M1-M3 and L1-L2 from exact 5b2b632 review:
operation/path-scoped vocabulary (including neutral unknown residuals),
precise missing recognized-field markers, leaf-level observed search terms,
correct return button, and bounded fallback notices. Semantic registry is
keyed by (service, operation); synthetic future operation renders through
the shared code. Added grouped cell, unknown field, mixed protocol, and
budget/fallback tests plus bilingual browser search, print leaf-path/value
and no-JS assertions. Reflow nested table rows on narrow screens using the
same DOM, improve column proportions and concise hierarchical keys, and keep
ordinary short print rules together. Focused 49/49 tests on Python 3.14 and
3.9, demo 4/4, workflow policy check and JS syntax passed. Full hosted CI,
targeted visual job 89 and independent limited re-review remain pending.
No release approval or final acceptance.

### 0.2.5 final scoped functional and visual acceptance (candidate)

Exact runtime candidate fd1eccce3931f75b5608dd11a8b5c8b12c973c66:
[CI 48945313937](https://github.com/git-ksk/aws-auto-inventory/actions/runs/48945313937)
all steps PASS: downstream 74, minimum Python 50, Moto 2, pinned dependencies,
standalone distribution, Chromium/WebKit, bilingual print leaf/path equality,
no-JS six enhanced sheets, all three fixed performance gates and A4 dense/detail
3/22 pages. The earlier 2d8a127 failed quoted-string search case was repaired
by decoding only marked JSON strings for an additional search term; original
lexical JSON and numbers unchanged.

Independent Codex GPT-6.3 Astra Medium final restricted review: ACCEPT;
all five original findings closed across recorded reviews. See PR #40
[review record](https://github.com/git-ksk/aws-auto-inventory/pull/40#issuecomment-7646995725).
No new material regression identified in the reviewed delta.

Actual visual jobs 97 and 100 completed; sampled comparison of SG, route and
EC2 desktop/mobile against 0.2.4, and both pages of actual SG A4 PDF inspected.
Three pages reduced to two; all ten sampled values verified in extracted
PDF text, typical rules no longer split and narrow nested tables stack
vertically. Final fd1eccce targeted job 106 on the same expanded single-account
fixture: both engines, both languages, 1280/390 widths, six operations each
(48/48 candidate and 48/48 baseline). Open chapter disclosure, activate
file link from contents using keyboard Enter, locate expected values in
visible parameters; explicit raw view only for VPC unknown-field source task
and return to parameters. Observed VPC/subnet/route references inspected in
their own files, not inferred joins. Actual Japanese desktop and English
mobile screenshots for all six generated; VPC/subnet/EBS screenshots
inspected in this turn plus preceding SG/route/EC2 review. Both versions
provide access to the expected values; candidate groups named sections and
directional columns, improving scanability rather than reducing navigation
steps. Some redundant headings, technical labels and whitespace remain.
Same-input 96-file comparison (job 106) recorded in browser/PERFORMANCE.md;
all 96 complete views retained and hosted gates passed. No exhaustive visual
certification, live AWS, CloudShell or physical printing; inherited upstream
dependency alerts remain separately tracked. No new runtime dependencies or
workflows. Scoped ACCEPT on reviewed runtime; final documentation-only
candidate CI and explicit publication approval required before release.

### 0.2.5 publication

Final documentation candidate ea71d5382c19bc9145a7670790169cd27f7cc48e
passed full hosted CI 48946106926. Maintainer explicitly authorized publication.
PR #40 merged at 13bee8590c4f56995a51ba5a65fb7cf7bb1cad21 with exactly the
reviewed candidate tree. Published report-v0.2.5 on 2026-12-12 17:31 JST.
Six-file standalone archive verified on Python 3.14.8 and 3.9.6, byte-identical
to the prevalidated candidate. SHA-256:
931874fab5a20a1e842162caaf4f61ee0fdc49310dfa9f2b5e5708b98068cb08.
Anonymous release download and checksum matched. Fictional Pages allowlist
updated at a143a39b3f57283e6f3cc429e35d099e45c53e68; all seven publicly
served files matched generated bytes, including four bilingual reports.
No real inventory or credentials published. Post-merge CI 48952608607
was still running at the initial publication reconciliation check.
Visual sampling, live AWS/CloudShell and physical-printer limitations and
inherited upstream findings remain as recorded above.

### 0.2.6 taxonomy foundation (candidate)

Maintainer approved Astra Medium design-document plan; frozen scope and
navigation/identity/budget/table/task contracts in DESIGN_DOCUMENT.md,
issue #42 and milestone 6. Six immutable optional DesignKind descriptors,
shared Name/ID-first heading with disambiguating ordinal, validated
unambiguous bounded tag strings, and resource kind as accepted enhanced
article heading. API remains searchable in provenance; generic and raw
fallback retain their legacy headings. Focused tests 52/52 on Python 3.14
and 3.9, demo 4/4, policy and JS syntax PASS. Existing main CI 48954273048
attempt 2 PASS after transient runner apt failure; no bypass. Integrated
0.2.6 CI, hierarchy/direct navigation, all six refined design tables and
actual visual acceptance remain pending. No public release.

### 0.2.6 document navigation candidate

Initial taxonomy candidate 1edb9da passed exact hosted CI 48969237079.
Plan released 0.2.5 views in original input order before optional navigation
upgrades; retain bounded derived markup, not a parsed snapshot. Reserve
accepted service and generic views before charging conservative scope/header
overhead and complete per-file direct link lists to existing budgets.
Display order is scope/domain/kind; source article IDs and record ordinals
remain unchanged. Stable-ID file filtering and direct record restoration
handle hidden local selections and raw/lazy switches. Use generic
navigation for non-upgraded files; over-limit link lists use existing
paginated record list. Added tests for ordering, same-name/ID isolation,
budget rollback, link limits, source fidelity by stable file ID and browser
navigation. Demo and Moto tests compare complete source mapping rather
than requiring filename display order. Focused 54/54 both Python versions,
demo 4/4, workflow policy and JS syntax PASS. Hosted exact-head CI,
independent scoped review and actual visual/task/PDF acceptance pending.
No release.

### 0.2.6 first table refinement candidate

Navigation remediation fbda9f1 and test-only 63256ec both passed hosted
CI (48980196978, 48980367560). Independent Astra Medium re-review closed
both original P2 findings; test subsequently waits for hashchange.
VPC/subnet optional design sections preserve original ownership and
released allocation; association state, address/placement/assignment
and captured DHCP separated. Exact emitted leaf mapping tested against
both views, including unknowns, malformed/empty arrays, null/false,
lexical numbers and hostile values. Structural-only table ancestors
remain once in related technical cells; actual extra leaves remain in
residual columns. Focused 55/55 Python 3.14 and 3.9, demo 4/4, workflow
policy and JS syntax pass.

Initial same-input local visual task 156 (Resource Guard/Pueue heavy)
passed 16/16 resource tasks per version (2 kinds x 2 languages x 2 engines
x 2 widths), no horizontal overflow; actual Japanese VPC screenshot
showed residual-column scaffolding and duplicated tag title. Corrected
both without losing leaves; final comparison job 160 is queued behind
other approved heavy work and is not yet evidence. Exact candidate full
CI, independent review, route/SG and EC2/EBS, final full task/print
acceptance pending. No release.

### Route/SG refinement candidate

VPC/subnet review found a missing original-key search term, fixed in
70b8e57; limited Astra re-review CLOSED and exact CI 48986947546 PASS.
Visual task 160 finished 2026-12-13 00:22 JST with 16/16 checks per version
and no horizontal overflow on the preceding appearance candidate
(before the hidden technical-key search fix). Japanese Chromium VPC
height 1204→1078 desktop, 1743→1528 mobile; subnet 807→755 and 1014→919.
Not final all-resource visual acceptance.

Route/SG optional sections and exact vocabulary implemented. Preserve
raw typed literals/paths in old/new actual markup, including malformed
arrays, conflicting target/association variants, peer descriptions,
unknown residuals, and source keys. Existing direction assertions
retained; updated test selectors for redundant technical titles and
association-first ordering. 56/56 focused tests in Python 3.14 and 3.9,
demo 4/4, policy and JS syntax PASS. Guarded same-input visual task 165
and exact hosted CI, independent scoped review pending. EC2/EBS not yet
refined. No merge or publication.

Route/SG candidate 79f6fa9: exact hosted CI 49001988575 PASS.
Independent Astra Medium scoped static review ACCEPT, no mandatory
findings; low test coverage recommendation for same-direction peer
description pairing. Added browser assertion of two distinct IPv4 peers
in one permission: exact paths, literal order, and shared source cell.
This is test-only; candidate runtime unchanged. Latest CI and guarded
visual task 165 pending. No final acceptance or publication.

### EC2/EBS refinement candidate

Route/SG test-only follow-up ee77be2 exact CI 49002298342 PASS; visual
task 165 still queued at start of this work. EC2/EBS optional design
sections and exact-path vocabulary implemented, preserving old profiles
and all emitted typed leaves in both views. Added fixtures for distinct
ENI/instance SG and deletion settings, IMDS change state and original
search terms, managed volume attachments with null instance/device,
malformed arrays and unknown residuals. Focused 57/57 Python 3.14 and
3.9, demo 4/4, JS syntax and workflow policy PASS. Hosted exact-head CI,
independent scoped review, all-six final same-input visual/task/print
acceptance pending. No merge or release.

### 0.2.6 integrated visual and print remediation

All-six runtime 4c8efff exact CI 49003372673 PASS and independent
Astra Medium scoped ACCEPT (detached execution, exit 0, final response
recovered in 75 seconds). Low malformed-container-label test suggestion
covered by the new focused regression. Route/SG visual 165 passed 16/16
per version, no horizontal overflow. All-six same-input job 175 passed
48/48 cases per version, 224/224 expected values per version, navigation
actions 104→48, median automated elapsed 255→131 ms (includes navigation
and value extraction, not a human usability study). Direct link to the
non-first subnet requires one action instead of three. 96 actual screen
captures and 24 A4 PDFs produced (Chromium PDF, two languages).
No screen table overflow or network requests.

Actual PDF render inspection identified orphaned inbound-rule heading
and notes and excess whitespace from whole-record keep-together.
Refined print section names and notes now live in repeating table headers;
screen headings stay unchanged, ordinary rows may paginate. Job 178
repeated 48/48 and 224/224 per version, 104→48 actions, median 256→137 ms.
Japanese subnet 3→2 pages vs the first candidate; inspected SG rules and
headings together, subnet no large first-page blank, EC2 identity/source
preserved. Twelve new PDFs: sampled configuration values and source
paths present (pdftotext raw/layout, whitespace normalized). EC2's
crowded ENI print table prompted a further print-only width adjustment
for five data columns; final guarded job 182 pending. No claim of
physical-printer or complete visual coverage. Focused 58/58 in Python
3.14 and 3.9, demo 4/4, syntax and policy pass; latest hosted CI and
final integrated review pending. No merge or release.

Final integrated Astra Medium independent static review of 9e2f57d
against 82046c0: ACCEPT, exit 0, no Blocker/P2, one Low recommendation.
No material identity/source, allocation, navigation/search, security,
fallback or print-specific issue found. Exact CI 49045838779 PASS.
Low: subnet omitted from full printed literal/path/visibility assertion.
Reused the six-profile refinedCards collection to cover every profile
in that assertion. Test-only follow-up, no renderer change. Exact
follow-up CI and final guarded PDF job 182 still required.

### 0.2.6 final candidate acceptance (2026-12-13 JST)

Runtime/test candidate b23b6d4ad6a2ec081ac14d6bc49028fa062e1d42:
exact hosted Downstream CI 49046419983 PASS, including the subnet print
coverage follow-up. Final independent Astra Medium static ACCEPT on
9e2f57d; zero Blocker/P2, one Low test omission corrected in b23b6d4,
with identical report.py. Detached review exit 0 and result recovered.

Guarded local job 182 completed successfully at 09:42:02 JST. Its ja/en
candidate HTML was independently regenerated from b23b6d4 and compared
byte-for-byte before the run. Same input vs report-v0.2.5:
48/48 cases each (6 resources × 2 languages × 2 engines × 2 widths),
224/224 expected setting values each, navigation actions 104→48
(no case worsened), automated median 230.5→128.5 ms (not human timing).
96 screen captures and 24 actual A4 PDFs generated; no observed screen
table overflow or network requests. All 12 new PDFs checked for sampled
values and source filename, using raw/layout text extraction with
whitespace normalization; no sampled omission. EC2 3 pages in each
language, all other resources 2 pages. Final rendered-page samples
confirm improved EC2 ENI column widths in both languages, subnet first
page populated, SG section heading remains attached to its rule table
(after earlier job 178 inspection, unchanged print section logic).
PDF inspection is sampled, not a physical printer certification.
CI provides complete emitted typed literal/path/visibility checks for
all six profiles; no inference or runtime dependency changes.
No outstanding mandatory review finding. Candidate accepted for
explicit merge/release approval; no merge or publication performed.

### 0.2.6 publication (2026-12-13 JST)

Explicit publication approval obtained. Final guidance-only candidate
5be63d7fc21c79f774e0b477fc2acb50368ab724 passed exact hosted CI
49047652956. PR #43 merged at c0b3b98a90810af4b763a80788a1beb70f1abf54,
with identical reviewed tree. Published report-v0.2.6 at 09:53:20 JST.
Standalone ZIP: 48,353 bytes; SHA-256
b28364818ff707f7241560904e0587fd31e7ff2e6de78a2f14a3758ea24fdd46.
Six-file archive verified on Python 3.14.8 and 3.9.6, identical to the
prevalidated archive. Anonymous ZIP/checksum downloads matched, tag
target verified. Fictional demo gh-pages commit
96ff664164ce30e84691c7e38fb31c07e2f0f9ba contains exactly eight
allowlisted files. HTTPS root and all seven served files matched the
reviewed generated bytes. Pages latest-build API returned HTTP 404;
actual public content verification passed independently. Local main
synchronized and merged feature branch removed. Main CI 49048062484
was running at initial reconciliation. Physical printing, live AWS and
CloudShell unverified; PDF visual coverage sampled; inherited upstream
dependency alerts remain separate. No registry release or new AWS calls.
Comparison integration remains separate 0.3.0 work.

### 0.2.7 final acceptance and publication (2026-12-13 JST)

Reviewed candidate 94247e0eeb323eabd42ad203aa957e0e74e283d8.
Exact hosted CI 49077903546 SUCCESS: 104 unit tests, 78 Python 3.9
report tests, two Moto integration tests, standalone archive and security
policy; 480 browser cases (96 released, 192 single, 192 multi), 36 actual
A4 PDF text checks and three absolute/relative performance fixtures.
Actual 10,000/10,001 input and 128 MiB output boundaries, direct-link and
record limits and aggregate derived budgets covered. Multi-page first
lazy expansion Chromium 298 ms / WebKit 81 ms on that runner.
Independent Astra Medium final static review of 1f8c654 returned HOLD
(3 blockers, 3 non-blockers, 2 enhancements); remediation 5660b40
and history/viewport test correction 94247e0. Limited re-review task
237, session 01a26e63-6a2b-7b13-961b-9778ee7de6da, exit 0, PASS:
all eight findings resolved, no new mandatory finding.
Previous 32 PDFs/70 raster pages and six supplementary specimens/eight
raster pages visually inspected at contact-sheet scale; no apparent
clipping, some sparse continuation pages. Empty VPC, global IAM scope,
S3 scan-region caveat and all 65 EBS rows preserved; physical printing
not certified. No new collector behavior or runtime dependencies.

Explicit release/public-demo approval received. PR #47 merged at
a2640549c2ffb5442eb5215be0ad968bf121dffd; exact tree equality with
94247e0 verified. Published report-v0.2.7 at 17:04:43 JST.
ZIP 56,027 bytes, SHA-256
08602d8984448bab9b728af11437f5e55b558ec8c34dbca528e5bff04ec0acee.
Six-file archive verified with Python 3.14.8 and 3.9.6;
downloaded release assets and checksum exactly matched the originals,
tag target verified. Public fictional demo gh-pages commit
d0f1741988a2d5de95add87e07b739b11035df92. Exact 90-file/four-directory
allowlist and candidate manifest verified before push; all 90 HTTPS
file downloads matched the local SHA-256 hashes after publication.
Local main fast-forwarded; merged PR #46 and #47 branches removed
locally and remotely. Main CI 49085083634 was running at initial
publication reconciliation. No real inventory, AWS calls, registry
release or privileged publishing workflow; inherited upstream
dependency alerts remain separate. Live collection, CloudShell and
physical printers remain unverified. Comparison integration is
separate 0.3.0 work.

### 0.2.8 acceptance and publication (2026-12-28 JST)

[PR #66](https://github.com/git-ksk/aws-auto-inventory/pull/66) addressed the 36 observations in [#65](https://github.com/git-ksk/aws-auto-inventory/issues/65). Independent Codex static review of 9e51294 found that rejected metadata could supply or suppress account names. The regression failed before the fix. Formatting now completes before alias collection. Independent re-review of 555b5368690e259ab35605deb4882745b3101ef4 returned GO with no mandatory fixes. Local synthetic checks also covered duplicate targets and account collisions. A combined account/region filter restoration test remains an optional improvement.

[Candidate CI](https://github.com/git-ksk/aws-auto-inventory/actions/runs/52127025704) passed 107 unit tests, 81 minimum-Python tests, two Moto tests, archive and policy checks, 480 browser cases including the baseline, 36 PDF checks and three performance fixtures. The approved merge at 91f45447fb633c8d0ebae5a64c0309f571f97b4a had the identical Git tree. [Main CI](https://github.com/git-ksk/aws-auto-inventory/actions/runs/52127871645) also passed.

On the final synthetic fixture both engines handled ambiguous IDs and clipboard denial. The manual selection retained all 65 EBS records. Both Chromium PDF layouts contained all 65 IDs with one search hit. Four captures matched the previously inspected opening, narrow, EC2 landing and hit screens. No physical printer, live AWS or CloudShell verification.

With explicit approval, published report-v0.2.8 at 00:17:12 JST. Verified the six-file ZIP on Python 3.14.8 and 3.9.6. The downloaded assets matched the originals and the tag resolved to the merged SHA. ZIP size 61,513 bytes, SHA-256
`ea0d770044e854c99c2eaae4171c21f9c122db399e8b2b0dfd86a9c871a42b36`.
The fictional demo at gh-pages 73504668b2fa9d5af1c9d7dd8ac6f03c879e2d32 retained the exact 90-file allowlist. All 90 HTTPS downloads matched [the manifest](demo/0.2.8-candidate.sha256).
