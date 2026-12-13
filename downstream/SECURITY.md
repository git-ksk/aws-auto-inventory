# Security baseline and release gates

This unofficial fork is public. Treat its Git history, PRs, logs and artifacts as publicly visible. The fork must not be trusted with real inventory data until the applicable gates below have passed. Assess the offline HTML generator, the upstream collection workflow, and repository/CI infrastructure as distinct security boundaries; a pass in one boundary does not certify the others.

## Repository controls

- Main requires PRs, resolved conversations, administrator enforcement, and disallows force pushes and deletion. Do not grant broad bypass permissions. The current single-maintainer setup has zero mandatory approvals; obtain independent review before release and add required approval if a second eligible maintainer is available.
- Enable secret scanning, push protection, Dependabot alerts and security updates, and private vulnerability reporting. Never configure AWS credentials or publishing tokens for this repository's CI.
- Keep Actions disabled until inherited workflows are reviewed. Inherited `release.yml` and `publish.yml` grant write permissions and must not execute in this fork. Before enabling Actions, ensure fork-safe guards or disable those workflows, pin actions to reviewed immutable SHAs, use least-privilege job permissions and no persistent credentials, and review any future upstream workflow changes. Never execute untrusted PR code with `pull_request_target` privileges. Add mandatory CI status checks once the CI is verified.
- Inherited workflows have explicit upstream-only job guards and SHA-pinned references. The downstream workflow is read-only with checkout credential persistence disabled. Its structural policy checker and negative regression tests are defense in depth, not a complete workflow security audit; review workflow changes before merging, including upstream sync and bot PRs. Once the guarded definitions are merged, verify repository action restrictions and disable inherited workflows at repository level where supported before permitting normal CI. Confirm actual downstream CI and skipped inherited jobs; only then require the passing check.
- Do not automatically merge dependency or upstream sync PRs. No automated publishing. Use only synthetic fixtures in tests; never upload actual reports or scan logs to public CI artifacts.

## Vulnerability ownership and upstream-first triage

| Finding | Default owner and response |
| --- | --- |
| Upstream scanner, dependencies or scan definitions | Upstream-first: verify affected versions and paths, track existing upstream issue/fix or report privately when appropriate, and integrate the upstream fix through a reviewed sync PR. |
| Downstream HTML generator and its dependencies | Fork maintainer: assess, fix and regression-test directly; prefer zero third-party runtime dependencies. |
| Fork settings, CI, release and artifact handling | Fork maintainer: remediate directly, even if the risky configuration was inherited. |

- Keep Dependabot alerts and security updates enabled. Upstream has a public weekly Dependabot configuration for pip and Actions; its private alert status and response SLA are unknown. Do not treat the existence of that configuration as evidence that upstream vulnerabilities are resolved.
- Review open alerts, upstream changes and duplicate bot PRs at least weekly; promptly triage material new findings. Record the advisory/CVE, affected version and component, actual supported execution/install path, evidence, severity/exposure, owner, disposition, upstream reference when available, mitigation, next review and release impact. Keep nonpublic exploit or inventory details out of public records.
- Distinguish `upstream pending`, `downstream fix required`, `mitigated`, `not applicable (evidence required)`, and `needs investigation`. Do not blanket-dismiss alerts or classify them as non-applicable solely because they are inherited, absent from a grep result, or marked read-only. Keep unresolved upstream alerts visible; review dispositions when the upstream SHA, usage or advisory changes.
- Prefer upstream fixes and avoid maintaining a parallel dependency tree. A temporary downstream patch, safe supported installation path, or explicit disabling of an affected feature is justified when an actual supported path is exposed to a material risk and upstream has no timely fix. Document the exception, add regression tests and retire the patch when an equivalent upstream fix lands. Do not merge bot changes solely to reduce the alert count.
- For an offline HTML-only release, all applicable downstream and repository/distribution risks must be addressed; no unresolved material exposure in its supported path, and no unassessed finding that could materially affect that path. Inherited findings demonstrably outside that path may remain open with evidence, limitations and a review plan. Do not require a zero-alert upstream repository merely to develop or release an independent offline generator. Do not claim the whole fork is vulnerability-free.
- A combined scanner/report workflow, or distribution that installs or executes upstream code, has an additional release gate: resolve and audit its actual dependencies (including transitive dependencies), review scan permissions and data exposure, and remediate or effectively mitigate material applicable findings before recommending that workflow. If exposure is uncertain or cannot be mitigated, withhold the affected workflow or distribution; do not relabel it as safe. Keep any upstream collection guidance clearly separate from offline-only support.

## AWS collection safety

- HTML generation reads previously captured JSON and must not make network or AWS calls. Use a narrowly scoped, temporary, read-only IAM session for any upstream collection.
- **Do not recommend the upstream `scan/sample/all_services.json` as a safe default.** The current definition contains `secretsmanager:get_secret_value`, SSM parameter retrieval, S3 object retrieval, log retrieval, and potentially billable Cost Explorer and CloudWatch APIs. Read-only is not synonymous with non-sensitive or free. API availability and required parameters vary; inclusion alone does not prove a call succeeds.
- Before documenting an integrated scan workflow, review each allowed operation, parameters and IAM permissions against AWS pricing and data exposure; exclude secret/data-plane reads and chargeable calls by default. Prefer an explicitly reviewed local scan file over remote scan definitions. Never ask users for broad read permissions simply to increase report coverage.
- Store real inventory and logs outside the working tree (or a dedicated ignored directory); verify staged paths and content before committing. Git ignore rules are defense in depth, not a guarantee. Reports may contain account identifiers, topology, tags, policies, configuration and other confidential values even without secret API calls. Keep artifacts private and do not upload to GitHub Pages.

## HTML generator release gates

- Escape untrusted keys, strings and metadata in every HTML context; avoid raw HTML injection, unsafe DOM sinks and executable data. Use an offline-compatible restrictive content security policy, no external assets and no network requests.
- Bound structural punctuation outside quoted JSON strings before parser allocation (0.2.1: 1,000,000 per file; explicit diagnostic for over-budget input, not a universal RSS guarantee). Constrain input traversal to the explicit snapshot directory; reject unsafe symlinks, handle malformed/oversized/deeply nested inputs gracefully, and prevent accidental input overwrite. Document output permissions and sensitive content handling. Preserve values and distinguish missing and failed data without silent truncation.
- Test hostile JSON payloads, embedded scripts, Unicode, nested data, file traversal and error cases; verify local-file browser operation and no outbound requests. Report findings and obtain independent acceptance before publication.

## Initial audit (upstream c456f64255d55501ebad70bd8942590440d0826c)

- The upstream `requirements-and-versions.txt` lists 17 exact pins. OSV batch lookup returned advisories for `filelock==3.20.3`, `urllib3==2.6.3`, and `virtualenv==20.36.1`. These are preliminary matches, not a verified exploitability assessment. The pinned boto3/botocore versions also appear inconsistent and need dependency resolution validation. No tracked code references this manifest in the checked tree.
- Treat the old pinned manifest as unvalidated; do not recommend installing it. No tracked reference was found, but manual installation and other usage remain possible. For a supported scanner workflow, validate advisory ranges, resolve the actual scanner and test dependency sets, audit transitive dependencies, and remediate or mitigate applicable material findings. Prefer upstream fixes; do not blindly change pins or claim the current dependency set is vulnerability-free.
- GitHub secret scanning reported zero alerts and a limited tracked-content pattern check found no candidate key matches at the audit point. Neither constitutes a full history or comprehensive secret scan. Perform a full history scan before release. After initial indexing, Dependabot reported 53 open alerts (14 high, 13 medium, 26 low; all in `requirements-and-versions.txt`): 29 filelock, 5 urllib3, 19 virtualenv. These inherited alerts remain open and require path-specific triage. They do not by count alone block offline HTML development or release; unassessed material exposure blocks the affected release path under the criteria above. Advisory counts are not counts of independently exploitable flaws in the scanner.

## Full-history check (2026-12-12)

Gitleaks 8.30.1 (release archive SHA-256 verified) scanned all available local refs with full-history traversal in the non-shallow clone. It reported 301 scanned commits and five generic-api-key candidates. All candidate commits are ancestors of the pinned upstream baseline; the affected historical files are absent from the current tree. No candidate value was published or tested against a live service. GitHub secret scanning reported zero open alerts; this does not invalidate the Gitleaks findings. Subsequent field-context review resolved all five findings as false positives for credential leakage: two EC2 ClientToken UUIDs in instance response data, and three Unsplash sharekey values in records explicitly marked private: false. EC2 ClientToken is an idempotency identifier, not an authentication credential (https://docs.aws.amazon.com/ec2/latest/devguide/ec2-api-idempotency.html and https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeInstances.html); Unsplash documents share_key in public collection response examples (https://unsplash.com/documentation). No live service validation was performed; this disposition is based on field semantics and the captured public status, not current service state. No credential value or historical resource identifier is reproduced here. No credential leak was established by these five results; no AWS Security report, revocation request or history rewrite is warranted on this evidence. Reopen if contrary evidence emerges. This does not constitute a guarantee that the entire historical repository contains no sensitive data.

## Scoped dependency assessment (2026-12-12)

The 53 indexed inherited alerts remain in the legacy root requirements-and-versions.txt only. The standalone supported renderer imports Python standard-library modules, does not install the root manifest, and does not invoke the upstream collector; its synthetic CLI/HTML tests require none of those packages. The separate Moto integration lock resolves its own dependencies (22 pinned packages; initial OSV query returned no matches), and the test-only browser lock had no npm audit findings at initial check. This is evidence that the inherited manifest is outside the offline renderer's defined install/execution path, not a dismissal or scanner safety claim. Advisory-specific exposure and the combined scanner workflow remain open. The five historical secret-scanning findings were dispositioned above; the standalone archive distribution is assessed separately from the whole repository. Reevaluate on upstream or dependency changes.

## CI contract and distribution checks

Both downstream workflows have reviewed exact-file SHA-256 contracts in tools/check_workflows.rb in addition to structural rules. Intentional workflow edits must update the reviewed digest and negative tests in the same reviewed PR. Changes to the checker, workflow or tests themselves still require maintainer review: this is accidental-regression protection, not a tamper-proof independent trust root against an adversarial PR changing its own required check. The GitHub-hosted runner, read-only token, no secrets or persisted credentials, selected pinned action, protected main and manual release approval remain separate controls.

CI now requires minimum discovered test counts and no skips/expected failures, audits all locked PyPI and npm test dependencies via OSV before installing them (advisory match or incomplete/unavailable response fails closed), checks the exact standalone ZIP and its unpacked smoke test on the runner Python and pinned Python 3.9.25. Python 3.9 is a legacy compatibility test only, not a recommendation to install an end-of-life interpreter on production systems. The uv Linux installer is pinned to version and SHA-256, then downloads its managed interpreter. Dependency and platform downloads remain external availability dependencies; OSV coverage and runner/browser/OS security cannot be guaranteed by these package checks. No package/report is published by CI. Weekly CI runs repeat the audit; the legacy upstream manifest is deliberately outside the supported archive/runtime and remains separately tracked.

### 0.2.2 path-safety candidate (#15)

Support stable parent-directory aliases, compare destination ancestry by filesystem identity, check directory resolution before writing, and exclusively create the file at the checked resolved destination. Existing leaf symlinks are not followed. Concurrent changes to the resolved input/output directory trees remain outside the supported local stable-filesystem contract; do not treat these checks as a hostile-filesystem sandbox. Review and regression gates still apply.

### Public demonstration boundary (0.2.3)

The sole public-report exception is the deterministic fictional demo built by downstream/demo/build_demo.py. No real inventory, arbitrary input path, logs or credentials are authorized for publication. For released 0.2.6 the boundary remains eight static files. For the 0.2.7 candidate, the exact literal SITE_FILES/SITE_DIRS in downstream/demo/build_demo.py enumerates 90 regular files and four directories; reject missing, unexpected or symlink paths. This proposed expansion is not deployment approval. Deploy only the version-specific reviewed static allowlist on a dedicated Pages branch after exact-head acceptance and explicit release/publication approval; verify SHA-256 for every published file. Keep custom CI read-only; no privileged publishing workflow. Verify public bytes, notices and version before linking. This exception does not relax private handling of generated inventory reports.

### 0.2.7 multi-page candidate

The new output directory is exclusive, outside the input snapshot by filesystem
identity, and uses generated filenames only. POSIX creation requests 0700 for
the directory and 0600 for files. The shared 128 MiB aggregate HTML limit
includes the index and repeated page shells; maximum 500 detail pages.
An exclusive staged index is published with a same-directory no-replace hard
link after validating detail page links and source membership. Unsupported
hard links or incomplete generation fail explicitly; private partial files
may remain. No crash-durability or hostile concurrent-filesystem protection
is claimed. The exact-head independent security/compatibility review and
full acceptance remain mandatory before release.


The 0.2.7 multi-page capacity remediation reserves mandatory HTML in a private
standard-library temporary spool in the destination parent before allocating
optional navigation. On a successful run the temporary file is closed and
removed before index publication. This may require up to the aggregate cap in
additional temporary disk space; the spool contains sensitive report data and
is subject to the same private local-filesystem assumptions. An interrupted
process or OS/filesystem failure is not a secure-erasure guarantee. No output
file is overwritten; the index remains unpublished on an earlier failure.
