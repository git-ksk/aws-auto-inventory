# Downstream development policy

This is an unofficial downstream fork of [AWS Auto Inventory](https://github.com/aws-samples/aws-auto-inventory), not a new AWS product. The upstream project remains the source of truth for inventory collection. Our sole initial extension is an offline, static HTML report for existing inventory JSON.

**[Public synthetic demo / 公開デモ](https://git-ksk.github.io/aws-auto-inventory/)** — English and Japanese, single-account and Organizations. Fictional data only; keep real inventory private.

## Scope and invariants

- Keep upstream collectors, scan definitions, authentication, CLI behavior, license and notices intact. Avoid changes to upstream files; isolate additions under `downstream/` wherever practical. The fork does not assume general maintenance of the upstream scanner or its dependency set; exceptions require the security triage described in [SECURITY.md](SECURITY.md).
- Initially consume the supported `scan.py` output, including single-account and Organizations layouts. Treat the in-progress package CLI separately until upstream makes its output usable.
- Generate reports without AWS credentials, API calls, AI, AWS Config, a web server, telemetry, CDNs or external assets. Prefer Python standard library and one self-contained HTML file.
- Support AWS CloudShell as the primary scan/generation workflow; local generation from previously captured JSON must also work. CloudShell itself has no additional charge, but upstream scans can invoke billable APIs. Do not promise that all scan definitions are free or safe. Document permissions, scan scope and cost caveats.
- Preserve actual values, types, nesting and source paths; distinguish empty, missing, invalid, failed and unsupported data. Never claim completeness beyond available inputs. Avoid inferring design intent from observed configuration.
- Inventory data can contain confidential settings. Escape untrusted input, prevent script injection and remote requests, never upload or commit real inventory or credentials. Document safe scan selection and artifact handling; use synthetic fixtures only.
- Do not imply AWS endorsement or official status. Retain Apache-2.0 license and NOTICE and identify downstream modifications.

## Upstream synchronization

- `origin` is the fork; `upstream` is `aws-samples/aws-auto-inventory`. Keep fork `main` stable. Work on short-lived feature branches.
- Inspect upstream changes at least weekly and promptly when a material security advisory or upstream security fix is identified. Fetch upstream, create a sync branch from fork `main`, merge `upstream/main`, and open a PR to **the fork's** `main`. Do not force-push or use a destructive sync that drops downstream changes.
- Review upstream collector changes and output layout changes, resolve conflicts deliberately, and run upstream and downstream regression tests before merging. Track the upstream SHA in sync PRs.
- Do not push directly to main, auto-merge, or publish releases without approval. Automation may propose sync PRs after the workflow is reviewed, but must not bypass CI or review.
- Keep Dependabot alerts and security updates enabled for visibility; inspect upstream fixes and bot PRs together rather than merging duplicate dependency changes. Do not dismiss inherited alerts merely because they are upstream-owned.
- If upstream adds equivalent HTML output, evaluate adopting it and retiring redundant downstream code rather than maintaining competing implementations.

## Maintainer references

- [demo/README.md](demo/README.md): deterministic fictional demo build and reviewed static publication procedure.

- [browser/README.md](browser/README.md): offline browser acceptance and performance tests.
- [integration/README.md](integration/README.md): account-free scanner-to-report integration tests.
- [USAGE.md](USAGE.md): offline generator usage and limitations.
- [UPSTREAM_SYNC.md](UPSTREAM_SYNC.md): read-only update watch and explicit sync PR helper.
- [ACCEPTANCE.md](ACCEPTANCE.md): implementation-side release evidence and open gates.
- [DESIGN.md](DESIGN.md): generic rendering contract, fixed MVP scope and acceptance strategy.
- [ROADMAP.md](ROADMAP.md): implementation sequence and status.
- [SECURITY.md](SECURITY.md): public repository baseline, scan safety and mandatory release gates.
- [CONTRIBUTING.md](CONTRIBUTING.md): contribution, upstream sync, versioning and release rules.
- [CHANGELOG.md](CHANGELOG.md): downstream changes only.
- [AGENTS.md](../AGENTS.md): repository-wide agent constraints.
