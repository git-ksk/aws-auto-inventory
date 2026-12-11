# Contributing to the unofficial HTML-report fork

Read README.md, DESIGN.md, SECURITY.md and ROADMAP.md before proposing work. The upstream project remains responsible for the collector; this fork focuses on offline HTML generation.

- Scope changes to an agreed roadmap item or a confirmed defect. Discuss scope expansions before implementation. Prefer a generic solution over per-service special cases.
- Use a short-lived branch and a PR targeting this fork's main. Keep upstream sync, downstream features, and unrelated dependency updates in separate PRs. For dependencies and security exceptions, follow SECURITY.md.
- For upstream-only defects, check upstream first; direct non-sensitive upstream-only reports there when appropriate. Never disclose vulnerabilities publicly; use the relevant private reporting process. No real AWS data, credentials, logs or customer artifacts in issues, PRs, screenshots, commits or CI.
- Include purpose, scope, upstream SHA, affected paths, tests/evidence, security and compatibility impact, and remaining limitations. Update design/roadmap/changelog as applicable. Do not claim tests were run unless they were. Use the downstream PR template or upstream-sync template in .github/PULL_REQUEST_TEMPLATE/.
- Do not push directly to main, force-push, merge, publish, modify security settings or trigger paid/live AWS operations without authorization. CI and review are prerequisites, not substitutes for approval. After an authorized merge, sync local main, confirm the remote head, remove only the merged obsolete branch if safe, and reconcile roadmap/changelog/issues.
- Preserve upstream copyright, Apache-2.0 license and NOTICE; identify changed files as applicable. Do not imply official AWS endorsement.

## Versioning and releases

- Track upstream baseline as a commit SHA and, when available, upstream release tag; a SHA is authoritative. Track the downstream report version separately using SemVer, initially 0.x. The initial baseline is c456f64255d55501ebad70bd8942590440d0826c (verify before implementation).
- Reserve distinct downstream tags such as report-v0.1.0. Never move/reuse upstream tags or publish under the upstream package name. No package registry publishing is planned for MVP. Use explicit non-official downstream release notes; describe upstream compatibility, known limitations and tested environments.
- Keep downstream/CHANGELOG.md separate from upstream CHANGELOG.md. Record upstream syncs with old/new SHA and compatibility evidence, independently of downstream feature entries. No automatic release publication. Follow SECURITY.md release gates and obtain approval before any release.
- If upstream adds equivalent functionality, assess adoption/removal of redundant downstream code rather than carrying parallel implementations forever.
