# Standalone report release procedure

Release scope: the Python standard-library-only HTML renderer for previously captured AWS Auto Inventory JSON. Unofficial fork, no AWS endorsement. Upstream baseline c456f64255d55501ebad70bd8942590440d0826c.

Highlights (including the published 0.2.2 release):
- Vertical parameters, collapsible nested data, optional small scalar-array table and full raw JSON. Large or complex data uses explicit complete JSON fallback.
- Single-account and Organizations snapshots; search and account, region, service and API filters.
- English/Japanese, self-contained HTML, local copy and print/PDF styling.
- Preserved JSON values and provenance, diagnostics, input/output limits and restrictive CSP.
- No AWS calls, credentials, AI, server or third-party runtime dependency.

Known limitations: no completeness guarantee; missing scanner output is not evidence of absent resources; no scan log parsing. Actual CloudShell and live collection are unverified. The upstream legacy test suite does not collect with modern Moto; the separate Moto integration passed. Inherited dependency alerts remain visible and are outside the standalone archive runtime path. See SECURITY.md and ACCEPTANCE.md in the repository. Keep real inventory and reports private.

## Authorized release procedure

Only after explicit approval and passing CI, merge the reviewed feature PR, synchronize local main and verify the exact merged commit. Do not use GitHub's automatic source archive as the supported standalone package; it contains upstream code and dependency manifests.

Build the reviewed allowlist from the merged commit (substitute its full SHA and approved version; do not type the angle brackets literally):

    python3 downstream/tools/release_package.py build --commit <merged-sha> --output inventory-report-v<VERSION>.zip
    shasum -a 256 inventory-report-v<VERSION>.zip

The build helper checks the exact six regular files from the specified Git commit, builds an exclusive ZIP, and smoke-tests the extracted renderer. The same helper is mandatory in CI; verify with a second supported Python interpreter using release_package.py verify on the trusted, reviewed archive only. Record SHA-256, attach the ZIP and checksum to a release using the separate tag report-v<VERSION> at the approved merged SHA. No registry publishing or automated release. GitHub-generated source archives remain upstream-inclusive and are not the supported standalone distribution. Verify tag, release, assets and checksum after publication, then reconcile roadmap and clean up only merged branches.

The initial release was published on 2026-12-12 JST at 094e78a9b05bc26ecec31aca77b0c67373c27b65; see ACCEPTANCE.md for the verification record. This procedure does not authorize subsequent releases.

Report-v0.2.0 was published on 2026-12-12 JST at 07b5fa4e9970176ca141f255840b8ec48072db6a; the verified release record is in ACCEPTANCE.md.

Report-v0.2.1 was published on 2026-12-12 JST at d1696942851a5ae108dd05fd082bacc8439e57a6; see ACCEPTANCE.md.

Report-v0.2.2 was published on 2026-12-12 JST at ee16685f14f82494467eab4fbe82207b43f7ea76; see ACCEPTANCE.md.

Report-v0.2.3 was published on 2026-12-12 JST at 16f0c15203483850ef9d32aaf1891d5e6ed0ce8c. The separately reviewed static public demo is served from gh-pages; see demo/README.md and ACCEPTANCE.md.

Report-v0.2.6 was published on 2026-12-13 JST at c0b3b98a90810af4b763a80788a1beb70f1abf54; see ACCEPTANCE.md for archive, demo and CI verification.

Report-v0.2.7 was published on 2026-12-13 JST at a2640549c2ffb5442eb5215be0ad968bf121dffd; see ACCEPTANCE.md for exact acceptance, archive and 90-file demo verification.

[Report-v0.2.8](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.8) was published on 2026-12-28 JST at 91f45447fb633c8d0ebae5a64c0309f571f97b4a. See ACCEPTANCE.md for the independent re-review, ZIP and demo checks.
