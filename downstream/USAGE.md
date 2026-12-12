# Offline HTML report 0.3.0 development preview

This standalone offline renderer converts already-captured JSON. It is not a certified scanner or CloudShell workflow. Start with synthetic data; keep real inventory private. The published 0.2.1 ZIP and checksum remain at https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.1 . Comparison is new in the unreleased 0.3.0 source. The renderer has no third-party runtime dependencies and does not call AWS.

For a first run without AWS credentials or any installed Python packages, use the fictional example from the repository root:

    python3 downstream/report.py downstream/examples/2026-01-01T12-00 -o /tmp/inventory-example.html --lang ja

Open the new file in a browser. Choose a different destination if it already exists. The example is synthetic and not a live AWS scan.

For your own already-captured JSON, use Python 3.9 or later:

    python3 downstream/report.py /path/to/output/2026-01-01T12-00 -o /private/path/inventory.html --lang ja

Select a single timestamp directory produced by the supported upstream scan.py, or an organization-timestamp directory. Output must be a new .html file outside the input tree. Open it directly in a browser; no server is needed. English is the default; Japanese UI is optional. The HTML contains configuration values and must remain private.

Supported layouts:
- timestamp/region/service-function.json
- organization-timestamp/account-id/account-scan-timestamp/region/service-function.json
- organization-timestamp/accounts.json and account-id/account_info.json

Exit codes: 0 = supported input files rendered with no detected input diagnostics (not a completeness guarantee); 2 = a report was generated with input diagnostics or no JSON results; 1 = fatal generation error (an I/O failure may leave incomplete output; do not distribute it). Existing output is never overwritten. On POSIX, output creation requests owner-only permissions; review permissions of the destination directory as well. Do not modify the input tree concurrently during generation.

Current defensive limits: 30,000 total directory entries (including non-JSON files and directories), directory depth 8, 10,000 JSON files, 16 MiB per file, 1,000,000 structural punctuation bytes outside quoted JSON strings per file (commas, colons, braces and brackets; counted before object allocation), 64 MiB total read, JSON nesting depth 80, 32 Mi characters formatted JSON per file and 128 MiB complete UTF-8 HTML output (including markup, metadata and diagnostics); the escaped result text also has a 128 Mi character intermediate cap. Limits are not measured performance guarantees. A file above the structural complexity budget is explicitly diagnosed, not partially rendered; even a file below 16 MiB may exceed this budget. A per-file failure is explicitly reported; aggregate limits or ambiguous account snapshots fail generation. Non-JSON logs are not parsed; upstream can omit empty results and failed API calls, so absence is not evidence of successful collection. Single-account ID is unknown unless encoded in source data; the report does not infer it.

The structured preview defaults to vertical parameters with collapsible nested containers when within presentation limits. Suitable small homogeneous scalar arrays also offer a compact table. Raw JSON is always retained for exact values, search and copy; print uses full raw JSON of filtered entries. Printed scope includes visible/total file counts, visible diagnostic count and active search/filter conditions where space permits. At the final byte-limit legacy fallback, the report warns printing may be filtered but omits the scope summary to preserve existing capacity; clear filters before exporting if a complete scope record is needed. If the optional table exceeds its budget, the parameter tree remains. Larger or complex entries and exhausted presentation budgets fall back to complete JSON with a notice, not truncation or a collection error. Where eligible, use the on-demand parameter browser: up to 2 MiB canonical UTF-8 JSON and 50,000 indexed values per file, one active lazy tree per report, 50 members per page and 2,000 mounted rows. Collapse branches to free display capacity; raw JSON is always available. Above those limits, use full raw JSON. At the complete HTML byte boundary, compact legacy raw-only rendering preserves the original capacity and explicitly announces the fallback. Structured presentation limits: 128 KiB pretty JSON per entry, 256 JSON/charged table nodes and 128 KiB derived markup per entry; 24,000 charged nodes and 8 MiB derived markup per report. The compact table is available only for 2–30 nonempty objects with identical keys, at most six scalar columns and at most 80 characters per formatted key/cell. These limits do not reduce the canonical JSON limits. See downstream/STRUCTURED_VIEWS.md in the repository for design details. Without JavaScript, raw JSON and available vertical views remain readable. Unknown fields and services need no mappings. Search and filters operate locally; copy uses the clipboard when permitted and otherwise selects the text. Use browser print/PDF. Local Chromium/WebKit E2E and a representative scale benchmark passed; see the repository documentation at downstream/browser/README.md and downstream/browser/PERFORMANCE.md (not bundled in the standalone ZIP). The initial browser CI passed. The CLI and renderer were also checked locally with Python 3.9, 3.13 and 3.14. Independent 0.2.0 structured-view review and limited re-review passed. Actual CloudShell compatibility is unverified and optional for the offline renderer. Prefer a maintained Python version. This does not certify a combined live scanning workflow. Do not use the upstream all-services definition as a safe default; see downstream/SECURITY.md in the repository for the separately gated collection workflow.


## Explicit comparison (0.3.0 preview)

Select two to six columns yourself; no automatic matching by AWS identifiers, filename, array order or environment. Each column takes a unique label, snapshot directory, exact relative JSON path and JSON Pointer. For example, using the fictional sample twice (same observed values, not two real environments):

    python3 downstream/report.py \
      --compare Production downstream/examples/2026-01-01T12-00 ap-northeast-1/ec2-describe_vpcs.json '' \
      --compare Staging downstream/examples/2026-01-01T12-00 ap-northeast-1/ec2-describe_vpcs.json '' \
      -o /tmp/comparison.html --lang ja

For actual comparison supply the intended roots and paths. Empty pointer means the complete JSON value; e.g. /Vpcs/0 selects the first member if that path exists. Array indices are explicit user selections, never inferred resource identities. Escape a literal ~ as ~0 and / as ~1 in pointer tokens. Keep ordinary snapshot mode separate.

Rows show exact object parameter paths; columns show selected values and overall row status. Objects compare ignoring key order; array order and number spelling matter. Empty containers and mixed types remain whole values; absent keys are distinct from null, and missing files, invalid JSON and unresolved pointers produce Unknown, not deletion or equality. Only selected sources are read; no claim about overall scan coverage. Full original parsed/pretty JSON of each valid selected source is shown below the table, including outside the selected subtree. Root paths and labels are included; keep reports private. No masking. Static HTML, horizontal scroll, browser Find, native text selection and landscape print. No JavaScript required. Comparison has separate bounds: 1 MiB/source, 4 MiB aggregate, 2,000 rows, 16 MiB complete HTML, 2–6 columns, labels up to 80 characters and paths/pointers up to 4096 characters. Exceeding limits fails explicitly; narrow the selection. Output must be new and outside every input root. Exit 0: all selections resolved; 2: diagnostic report for unavailable selections; 1: fatal error. Differences alone do not cause failure.

## Optional CloudShell compatibility smoke (not yet executed on CloudShell)

AWS documents an Amazon Linux 2023 environment with Python 3 preinstalled: https://docs.aws.amazon.com/cloudshell/latest/userguide/vm-specs.html . Use an existing authorized CloudShell session only. Verify Python 3.9 or newer; do not create AWS resources, run the scanner, or install the legacy upstream requirements for this smoke test.

Upload and extract the reviewed standalone renderer archive (or use the equivalent reviewed source files), change into its inventory-report directory, then run:

    python3 --version
    umask 077
    output=$(mktemp -d)
    python3 -I downstream/report.py downstream/examples/2026-01-01T12-00 -o "$output/inventory.html" --lang ja
    test -s "$output/inventory.html"
    printf '%s\n' "$output/inventory.html"

Use CloudShell Actions > Download file with that absolute path, open the downloaded HTML locally, and verify both synthetic sample entries, search, filters and no external requests. See https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html . This procedure uses only fictional data and does not invoke any AWS service API from the renderer. Do not interpret the procedure as an actual CloudShell test result or an accepted live scanner workflow.
