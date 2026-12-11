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
3. Five inherited historical secret candidates remain unresolved (not current source); private owner/upstream assessment is required. No live credential validation, public disclosure or upstream-history rewrite. See the upstream SECURITY.md reporting instructions.
4. Actual CloudShell execution has not been tested. The synthetic offline sample can be used for a no-AWS-call smoke test in an already authorized CloudShell environment, but live collection, its permissions, billing and actual scanner dependency set are separate, unaccepted gates. Do not provision an AWS account or run AWS APIs merely for this review without explicit approval.
5. Upstream maintenance PR #6 merged (66242ad); read-only watch activated and on-demand run 48822354031 passed. Disposable Git integration tests cover changed upstream, draft proposal, unchanged main, policy rejection and existing branch protection. First scheduled run and real changed-upstream GitHub PR are not yet exercised. The combined branch after main integration passed 24 local unit tests; verify the latest combined CI before acceptance.
6. No release or merge of the feature is approved by this document. Obtain independent acceptance, resolve applicable blockers, and then obtain explicit release approval. Do not claim combined scanner/CloudShell support or a vulnerability-free fork before the respective gates pass.
