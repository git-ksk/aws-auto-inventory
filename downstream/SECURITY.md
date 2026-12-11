# Security baseline and release gates

This unofficial fork is public. Treat its Git history, PRs, logs and artifacts as publicly visible. The fork must not be trusted with real inventory data until the applicable gates below have passed.

## Repository controls

- Main requires PRs, resolved conversations, administrator enforcement, and disallows force pushes and deletion. Do not grant broad bypass permissions. The current single-maintainer setup has zero mandatory approvals; obtain independent review before release and add required approval if a second eligible maintainer is available.
- Enable secret scanning, push protection, Dependabot alerts and security updates, and private vulnerability reporting. Never configure AWS credentials or publishing tokens for this repository's CI.
- Keep Actions disabled until inherited workflows are reviewed. Inherited `release.yml` and `publish.yml` grant write permissions and must not execute in this fork. Before enabling Actions, ensure fork-safe guards or disable those workflows, pin actions to reviewed immutable SHAs, use least-privilege job permissions and no persistent credentials, and review any future upstream workflow changes. Never execute untrusted PR code with `pull_request_target` privileges. Add mandatory CI status checks once the CI is verified.
- Do not automatically merge dependency or upstream sync PRs. No automated publishing. Use only synthetic fixtures in tests; never upload actual reports or scan logs to public CI artifacts.

## AWS collection safety

- HTML generation reads previously captured JSON and must not make network or AWS calls. Use a narrowly scoped, temporary, read-only IAM session for any upstream collection.
- **Do not recommend the upstream `scan/sample/all_services.json` as a safe default.** The current definition contains `secretsmanager:get_secret_value`, SSM parameter retrieval, S3 object retrieval, log retrieval, and potentially billable Cost Explorer and CloudWatch APIs. Read-only is not synonymous with non-sensitive or free. API availability and required parameters vary; inclusion alone does not prove a call succeeds.
- Before documenting an integrated scan workflow, review each allowed operation, parameters and IAM permissions against AWS pricing and data exposure; exclude secret/data-plane reads and chargeable calls by default. Prefer an explicitly reviewed local scan file over remote scan definitions. Never ask users for broad read permissions simply to increase report coverage.
- Store real inventory and logs outside the working tree (or a dedicated ignored directory); verify staged paths and content before committing. Git ignore rules are defense in depth, not a guarantee. Reports may contain account identifiers, topology, tags, policies, configuration and other confidential values even without secret API calls. Keep artifacts private and do not upload to GitHub Pages.

## HTML generator release gates

- Escape untrusted keys, strings and metadata in every HTML context; avoid raw HTML injection, unsafe DOM sinks and executable data. Use an offline-compatible restrictive content security policy, no external assets and no network requests.
- Constrain input traversal to the explicit snapshot directory; reject unsafe symlinks, handle malformed/oversized/deeply nested inputs gracefully, and prevent accidental input overwrite. Document output permissions and sensitive content handling. Preserve values and distinguish missing and failed data without silent truncation.
- Test hostile JSON payloads, embedded scripts, Unicode, nested data, file traversal and error cases; verify local-file browser operation and no outbound requests. Report findings and obtain independent acceptance before publication.

## Initial audit (upstream c456f64255d55501ebad70bd8942590440d0826c)

- The upstream `requirements-and-versions.txt` lists 17 exact pins. OSV batch lookup returned advisories for `filelock==3.20.3`, `urllib3==2.6.3`, and `virtualenv==20.36.1`. These are preliminary matches, not a verified exploitability assessment. The pinned boto3/botocore versions also appear inconsistent and need dependency resolution validation. No tracked code references this manifest in the checked tree.
- Treat the old pinned manifest as unvalidated; do not recommend installing it. Validate individual advisory affected ranges, resolve the actual scanner and test dependency sets, audit all transitive dependencies, and remediate before release. Prefer an upstream fix where appropriate; do not blindly change pins or claim the current dependency set is vulnerability-free.
- GitHub secret scanning reported zero alerts and a limited tracked-content pattern check found no candidate key matches at the audit point. Neither constitutes a full history or comprehensive secret scan. Perform a full history scan before release. After initial indexing, Dependabot reported 53 open alerts (14 high, 13 medium, 26 low; all in `requirements-and-versions.txt`): 29 filelock, 5 urllib3, 19 virtualenv. Treat this as an open release blocker until remediated and re-audited; advisory counts are not counts of independently exploitable flaws in the scanner.
