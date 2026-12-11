# Downstream HTML report changelog

Only changes to this unofficial fork are listed here. Upstream releases and history remain in the root CHANGELOG.md.

## 0.1.0 (release candidate; unpublished)

### Policy
- Define a thin upstream-following fork, scoped vulnerability ownership and an offline HTML-only MVP.
- Establish generic rendering, value fidelity, portability, compatibility and security acceptance criteria.
- Establish separate downstream versioning, contribution rules and agent constraints.

### CI security
- Isolate inherited jobs to the upstream repository, pin action references and add a read-only downstream workflow with structural policy tests. Activated restricted downstream CI, disabled inherited workflows and required the verified policy check on main.

### Development preview
- Add standalone offline HTML renderer, synthetic unit tests and usage/limitations.
- Add a test-only, hash-pinned Moto integration suite exercising the real upstream scanner without an AWS account, with network guards and JSON-to-HTML fidelity checks. Local Chromium/WebKit E2E and the representative scale benchmark passed; browser CI, CloudShell and release acceptance remain pending.

Added a fictional offline quick-start example and CLI checks; initial browser CI passed. Historical credential-scan findings were dispositioned as false positives by field-context review.

- Upstream maintenance helper merged in separate PR #6; read-only watch enabled and first manual run passed. First scheduled and real changed-upstream runs remain unverified.

- Bound total input tree entries/depth and complete UTF-8 HTML bytes; avoid unnecessary search-reset work.

Standalone offline archive prepared for approval. CloudShell and integrated collector acceptance remain pending; no release published. Initial upstream baseline: c456f64255d55501ebad70bd8942590440d0826c.
