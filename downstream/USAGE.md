# Offline HTML report 0.2.4

This standalone offline renderer converts already-captured JSON. It is not a certified scanner or CloudShell workflow. Start with synthetic data; keep real inventory private. Download the versioned standalone ZIP and checksum from https://github.com/git-ksk/aws-auto-inventory/releases . The renderer has no third-party runtime dependencies and does not call AWS.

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

Exit codes: 0 = supported input files rendered with no detected input diagnostics (not a completeness guarantee); 2 = a report was generated with input diagnostics or no JSON results; 1 = fatal generation error (an I/O failure may leave incomplete output; do not distribute it). Existing output is never overwritten. On POSIX, output creation requests owner-only permissions; review permissions of the destination directory as well. Ordinary aliases of parent directories are supported; the resolved destination must be outside the input directory by filesystem identity. Generation checks directory resolution again before writing to the resolved destination. Do not change the input or output directory trees concurrently during generation; this is not a hardened sandbox against hostile filesystem mutation.

Current defensive limits: 30,000 total directory entries (including non-JSON files and directories), directory depth 8, 10,000 JSON files, 16 MiB per file, 1,000,000 structural punctuation bytes outside quoted JSON strings per file (commas, colons, braces and brackets; counted before object allocation), 64 MiB total read, JSON nesting depth 80, 32 Mi characters formatted JSON per file and 128 MiB complete UTF-8 HTML output (including markup, metadata and diagnostics); the escaped result text also has a 128 Mi character intermediate cap. Limits are not measured performance guarantees. A file above the structural complexity budget is explicitly diagnosed, not partially rendered; even a file below 16 MiB may exceed this budget. A per-file failure is explicitly reported; aggregate limits or ambiguous account snapshots fail generation. Case variants of the .json extension count toward the file limit and receive an unsupported-extension diagnostic with the original path; only the upstream lowercase .json spelling is supported. A snapshot containing only recognized organization metadata paths explicitly warns that no API result files were observed; valid metadata alone retains exit 0, while malformed inputs retain the existing diagnostic exit contract. Valid empty API results are still API results. Non-JSON logs are not parsed; upstream can omit empty results and failed API calls, so absence is not evidence of successful collection. Single-account ID is unknown unless encoded in source data; the report does not infer it.

The document view uses account/scan-region/service chapters, a contents navigator and bordered parameter/value sheets. Known API result shapes (VPC, subnet, security group, instance, volume, RDS instance, bucket, IAM role, Lambda function) offer observed-record lists with optional identifiers and selected source fields. Unknown API root arrays of 10–250 homogeneous nonempty objects with up to six short scalar columns may also use generic ordinal-based lists without inferred identifiers. The list shows up to 25 records per page and one selected detail; list search and pagination are screen-only. List search uses record headings and parameter rows, excluding repeated print-source headers. Global search and filters select whole input files (including stable displayed labels and source provenance); copy always uses the complete source JSON. The technical checkbox shows exact bracket paths. Original keys remain visible when localized labels are used. Unknown shapes use generic parameter sheets within the ordinary limits, with explicit JSON/lazy fallback otherwise. The region is the collection path, not a claim that a global resource resides there. Identifiers are heading aids, never inferred identity or cross-file matching.

Print includes all records of selected files, not just the currently selected record or page. A complete homogeneous matrix is preferred for eligible lists of at least ten records when it fits the shared presentation budget; it includes every original key and literal value, source path and row ordinal. Select Print individual sheets to use the detailed layout instead. Short records prefer a single page, longer records may span pages with repeating source/record headers. Full JSON is printed for files without a complete sheet. Printed scope records visible/total files, diagnostics, and active report search/filter conditions including significant whitespace. At the final byte-limit legacy fallback the scope summary is omitted with a warning; clear filters for a complete export. Without JavaScript all static record details and raw JSON remain accessible. Copy uses the clipboard when permitted and otherwise selects the full source JSON, with localized feedback; clipboard writes are serialized.

Presentation budgets are unchanged for generic shapes: 128 KiB canonical source, 256 charged nodes and 128 KiB markup per file; recognized record-list shapes and eligible homogeneous generic arrays may use up to 250 records, 4,096 charged nodes (including list rows) and 512 KiB markup per file, still within 128 KiB canonical source. Both share the existing aggregate limits of 24,000 charged nodes and 8 MiB markup. Unsupported/excessive shapes, exhausted budgets, or complete HTML limits retain complete raw JSON and the existing optional on-demand tree (up to 2 MiB source, 50,000 values, one mounted tree, 50 members/page, 2,000 mounted rows). A failed candidate index retains the existing tree; bounded candidate and active indexes can coexist transiently. No values are silently truncated; an optional compact table can be omitted without losing a complete sheet. Final legacy compact capacity is retained. See STRUCTURED_VIEWS.md and ACCEPTANCE.md for details. Actual CloudShell compatibility is unverified and optional for the offline renderer. Prefer a maintained Python version. This does not certify a combined live scanning workflow. Do not use the upstream all-services definition as a safe default; see downstream/SECURITY.md in the repository for the separately gated collection workflow.

## CloudShell smoke procedure (not yet executed on CloudShell)

AWS documents an Amazon Linux 2023 environment with Python 3 preinstalled: https://docs.aws.amazon.com/cloudshell/latest/userguide/vm-specs.html . Use an existing authorized CloudShell session only. Verify Python 3.9 or newer; do not create AWS resources, run the scanner, or install the legacy upstream requirements for this smoke test.

Upload and extract the reviewed standalone renderer archive (or use the equivalent reviewed source files), change into its inventory-report directory, then run:

    python3 --version
    umask 077
    output=$(mktemp -d)
    python3 -I downstream/report.py downstream/examples/2026-01-01T12-00 -o "$output/inventory.html" --lang ja
    test -s "$output/inventory.html"
    printf '%s\n' "$output/inventory.html"

Use CloudShell Actions > Download file with that absolute path, open the downloaded HTML locally, and verify both synthetic sample entries, search, filters and no external requests. See https://docs.aws.amazon.com/cloudshell/latest/userguide/getting-started.html . This procedure uses only fictional data and does not invoke any AWS service API from the renderer. Do not interpret the procedure as an actual CloudShell test result or an accepted live scanner workflow.
