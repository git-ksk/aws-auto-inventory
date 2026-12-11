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
