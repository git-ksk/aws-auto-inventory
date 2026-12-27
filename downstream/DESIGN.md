# Downstream HTML report design contract

Status: agreed design constraints; not an implementation or a claim of tested compatibility.

## Purpose and boundaries

Render previously captured upstream inventory JSON as a portable, human-readable configuration reference. The upstream collector is the source of truth. The report is an observation of a scan, not proof that the AWS environment is fully inventoried or a statement of intended architecture.

- Initial interface: a separate Python CLI under this directory, taking an explicit snapshot directory and HTML output path. No AWS credentials, network, server, AI, AWS Config, or third-party runtime packages. Use Python standard library and browser-native capabilities; justify any exception in a separate design review.
- One self-contained UTF-8 HTML document, opened via file://, without CDN, fonts, remote images, external scripts, telemetry or fetch calls. CloudShell is the primary integrated workflow; generation from local JSON is supported independently.
- Japanese and English UI labels; preserve original API keys, values and identifiers in both languages. Do not require a per-service translation dictionary. Browser print/PDF is sufficient; no separate PDF generator.
- MVP includes account/region/service/API navigation, search and filters, readable nested data, provenance, copy of configuration values (with a file://-compatible fallback) and print styling. Core data remains readable without JavaScript. No replacement collector, custom API calls, Excel, architecture diagram, hosted dashboard, AI, automatic publication or unrelated feature additions.

## Generic input and rendering

- Start with a known upstream commit and verify actual output layouts in source and synthetic fixtures. For scan.py, the single-account layout is timestamp/region/service-function.json. Organizations adds organization timestamp/account ID/account scan timestamp/region, with accounts.json and account_info.json metadata. Confirm exact shapes and error representations in the compatibility tests. Do not infer an account ID absent from the source; label it unknown unless supplied explicitly and record its provenance.
- A layout adapter identifies the files and metadata. The generic renderer recursively handles objects, arrays, strings, numbers, booleans and null, including root scalar values, empty arrays/objects, Unicode, nested structures and new service/API names. Retain original keys, array order, value types and numeric precision; never truncate or silently omit values. Avoid unsafe conversion of large integers to JavaScript Number. If limits are exceeded, explicitly fail/report the affected input, rather than presenting it as complete.
- Service-specific presentation is optional and additive: never make a fixed service list, translation map or custom renderer necessary for visibility. A newly observed service or field should appear without a code change if its input layout is supported.
- Keep file-relative provenance and observed timestamps when present; distinguish report generation time from scan time. Separate input file counts from resource counts; do not fabricate resource counts from arbitrary JSON. Distinguish observed empty/null, malformed input, explicitly reported failures and missing expected outputs. Without a manifest, logs or scan definition, a missing result cannot establish that a resource is absent or that an API failed. Do not silently convert unknown into zero, false or success.
- Do not silently combine independent snapshots or overwrite source files. Reject or explicitly report ambiguous/unsupported layouts, malformed JSON and duplicate object keys rather than silently discarding data. Stable ordering and reproducible output are preferred; document any time-dependent metadata.
- Security constraints and limits in SECURITY.md apply to all inputs and output. Reports can contain confidential configuration and must remain private.

## Acceptance and test strategy

| Area | Required evidence before applicable release |
| --- | --- |
| Value fidelity | Synthetic fixtures covering all JSON types, deep nesting, large numbers, unknown services/fields and both account layouts; compare rendered values and paths to parsed input, not screenshots alone. |
| Error semantics | Malformed files, missing/failed outputs, duplicate keys, empty results, ambiguous snapshots and unsupported layouts; verify visible diagnostics and documented exit status. |
| Browser behavior | Offline file:// E2E on Chromium and WebKit; navigation, search, filters, copy fallback, Japanese/English, printing and basic keyboard accessibility. |
| Security | Hostile keys/values, HTML/script injection, traversal, symlinks, overwrite protection and zero outbound requests; synthetic data only. |
| Scale | Benchmark representative large synthetic snapshots with recorded input size, file count, generation time, output size, browser open/search responsiveness and memory where measurable; document tested limits. Set numerical acceptance thresholds before formal acceptance, not retrospectively. |
| Compatibility | Test fixtures pinned to upstream SHA, run upstream regression tests on sync, and verify no behavioral change to collector. |
| Environment | Test documented Python support on CI and local environments; validate offline generation on CloudShell before claiming support. Validate live collection separately under SECURITY.md. |
| Review | Self-review and independent acceptance of initial release and material security/compatibility changes. Record failures, untested paths and limitations. |

No feature may claim release readiness merely because tests exist. See ROADMAP.md for status; fixtures and thresholds are implementation deliverables.

## Structured presentation direction (post-MVP; agreed 2026-12-12 JST)

The presentation layer remains shape-based rather than AWS-service-based. For 0.2.0, prioritize vertical parameter sheets and hierarchical, collapsible detail; do not make a wide table the default for every array. Use optional compact lists or tables only for suitable arrays, with a readable fallback for mixed shapes, deep objects and long values. The original JSON representation must remain available and copyable. Derived presentation must not change types, numeric precision, array ordering or provenance, hide unknown keys, or conflate absent with null/empty. Search, filtering, keyboard usability, no-JavaScript readability and printing must continue to work; establish output/DOM growth limits and measure performance before acceptance.

Environment/resource comparison is a later milestone, not part of 0.2.0. The user explicitly selects the compared inputs and correspondence; display parameter paths vertically and selected inputs horizontally. Do not infer environment labels or resource identity, silently align unrelated array members, combine snapshots by default or equate missing scan output with deletion. Comparison design must explicitly address path identity, missingness and array order.

These are approved product directions, not yet implemented features. Detailed acceptance criteria and scope are to be established per milestone; see ROADMAP.md.


## Shared presentation model (0.2.4)

Keep the standalone single-file Python distribution, but separate internal responsibilities.
The canonical parser and source entry retain all JSON types, numeric lexemes, source
paths and existing input constraints. A transient `RecordPlan` contains ordered
`ObservedRecord` references with exact tuple paths and optional overview columns.
It is never a persistent copy of the parsed tree or an inferred resource identity.
The shared preorder `parameter_nodes` traversal feeds presentation without changing
the input. The same paths and typed values are available to future comparison
and masking work, but neither feature is implemented by this refactor.

Optional `ResourcePresentation` definitions centralize bilingual resource names,
observed identifier keys, supported record path and overview fields. The two
supported adapters are root arrays of objects and root wrapper arrays with a
single named object-array field. Wrapper siblings and empty wrappers retain their
original data. Unknown inputs still use generic rendering; a new adapter shape
needs explicit validation rather than guessed identity. A shared field-label map
is presentation-only and exact source keys remain visible. Adding an operation
with either supported shape requires only one registry entry and regression fixtures.

HTML is a bounded projection of these models. Record search consumes explicitly
marked `data-record-term` regions generated from record headings and parameter
rows, independent of styling classes, print-only source headers and controls.
Do not duplicate full records in a search index: that would consume the same
derived byte budget and prematurely force JSON fallback. Keep canonical JSON
copy and global file/provenance search unchanged. No runtime dependencies,
new workflow or package layout change.


## Service-aware presentation direction (0.2.5)

The generic shape-based renderer remains authoritative for complete fallback.
Optional service profiles improve headings, grouping, overview columns and
nested tables without changing captured source values, scope or semantics.
The selected profile is a bounded presentation, not an inventory-completeness
or topology assessment. The approved initial six-operation scope, adapter
contract, residual-field requirements, user-task acceptance and CI strategy
are defined in SERVICE_VIEWS.md. Do not replace the shared renderer with
mandatory service-specific templates; no new collector behavior is approved.

## 0.2.8 presentation boundaries

Use explicit organization id/name pairs only. Conflicts suppress the alias. Treat related IDs as navigation aids within one validated snapshot. Resolve only unique rendered targets in a known matching account and region. Missing targets, ambiguous IDs and unknown accounts keep a manual lookup route. Search can select a record but cannot narrow the JSON used for copy or print.

Unit hints use operation and field together. Sources are [EBS volume size](https://docs.aws.amazon.com/en_en/ebs/latest/userguide/ebs-creating-volume.html), [Lambda configuration](https://docs.aws.amazon.com/lambda/latest/api/API_FunctionConfiguration.html) and [RDS instance properties](https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DBInstance.html). Do not infer units from a key alone.
