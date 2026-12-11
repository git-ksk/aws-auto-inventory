# 0.2.0 structured parameter presentation design

Scope: improve offline readability without service-specific mapping or a change to the collector. Compare environments, masking and live CloudShell validation are separate milestones.

## Display contract

- The original pretty JSON remains the canonical, copyable and searchable representation. The server generates optional HTML using the same validated values, never browser numeric conversion. Default enhanced view is a vertical parameter sheet: original object keys and array indices with exact JSON literals. Nonempty nested containers use native details/summary with type and member counts, collapsed initially. Root scalars and empty containers remain explicit. Counts describe JSON members, not AWS resources.
- An optional compact table is available only for a nonempty array of 2–30 objects with identical nonempty key sets, at most 6 columns, scalar cells, and at most 80 characters per formatted key/cell. Preserve first object's key order and row order; heterogeneous, nested or wide data use the tree, never inferred keys or missing-cell guesses.
- Per input: at most 128 Ki UTF-8 bytes of source pretty JSON considered for structured presentation, 256 JSON nodes, 128 KiB derived markup. Across one report: 24,000 structured nodes and 8 MiB additional markup. Budget includes table markup (cell nodes charged separately). In deterministic sorted path order, entries exceeding any structured budget use the full existing JSON with explicit localized fallback notice; this is not a collection error. No partial structured view or truncation. Preserve original 128 MiB complete output limit; if the optional presentation would exceed it, retry raw-only with explicit notice. If raw-only exceeds it, fail as before.
- Native details are keyboard-operable. JavaScript enables mutually exclusive view controls; without JS show raw JSON plus any vertical hierarchy, with no nonfunctional view/copy/filter controls. Copy always copies full canonical JSON; if clipboard unavailable switch to raw and select it. Search matches canonical JSON and existing provenance regardless of selected view, not duplicated markup or UI labels. Print always uses complete raw JSON of filtered entries, not collapsed/truncated details; explicit print note. No inferred environment identity.
- Escape all keys and values in HTML, use static CSS and scripts with existing CSP, no external assets/network. Do not inject dynamic HTML using browser APIs.

## Acceptance before release

- Preserve existing generation, file/byte/depth limits, exact JSON extraction and all previous regression tests.
- Unit tests for types, numeric lexemes, hostile keys/values, order, empty/mixed shapes, table eligibility, budget boundaries, deterministic output and raw-only fallback. Browser tests on Chromium/WebKit: vertical/default view, keyboard details, optional table, switch/raw copy/fallback, search across collapsed content, no JS, print, offline/no errors.
- Keep original benchmark gates unchanged (1,000 files / 20,000 records; generation <=15s, output <=40 MiB, open <=20s, search/reset <=3s, Python peak RSS <=512 MiB). Include a second structured-rich fixture with 200 files of 20 scalar settings, same thresholds, require 200 structured views and correct search count. Record actual metrics; no threshold changes after measurement. Browser memory not measured.
- This is a bounded hybrid presentation, not a claim that every file can use structured view. Validate on synthetic data; review before release.
