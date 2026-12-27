# Public synthetic HTML demo

This demo is part of the unofficial downstream renderer, not a live AWS environment.
The generator uses only fixed fictional Python literals and the reviewed renderer.
It accepts a new output directory, never an inventory input path, does not call AWS
or use real credentials, and performs no deployment. It intentionally does not
publish the source snapshot JSON files, logs, repository contents, caches or secrets.

## Build and verify

From a clean, explicitly reviewed release commit:

    python3 downstream/demo/build_demo.py /path/to/new-demo-directory

The 0.2.7 released output must consist of exactly 90 regular files and four
directories. The eight existing root files are retained: `.nojekyll`,
`index.html`, `single-en.html`, `single-ja.html`, `organization-en.html`,
`organization-ja.html`, `LICENSE`, `NOTICE`. The four new directories are
`single-en`, `single-ja` (13 files each), `organization-en`, and
`organization-ja` (28 files each). Each has an index and fixed numbered
detail pages. The authoritative exact path-by-path allowlist is the literal
`SITE_FILES` and `SITE_DIRS` in [build_demo.py](build_demo.py); no glob,
range or recursive copy from an arbitrary source is an authorization to publish.
The build verifies exact file and directory membership and rejects symlinks.
Check independent builds for byte equality; the report data, relative links and
visible notices on every report page are tested against the fixed synthetic
fixtures in test_demo.py. The reports
preserve the renderer CSP and native UI. The added notice is static and visible
without JavaScript and in print. No actual scan or authenticated provenance is
claimed. The ordinary warning to keep real inventory reports private still applies.

## Publication boundary

After explicit release approval and exact-candidate CI/review, build from the
merged release commit. Inspect the exact allowlist and SHA-256 of every generated
file; deploy only these files as the entire root of a dedicated, static
`gh-pages` branch. Do not copy the working tree, use an arbitrary inventory
directory, enable custom privileged publishing workflows, or deploy from an
unreviewed PR. Configure Pages for `gh-pages` and root. Verify the actual HTTPS
index, all four existing single HTML URLs, all four new multi-page indexes and their details, source version, notices, local links, and downloaded hashes of every allowed file before
advertising the URL in README. No external resources are loaded by the demo;
the repository link is an explicit user navigation. GitHub Pages is a hosting
service and receives ordinary HTTP requests; this does not change the local
renderer into a hosted service. Do not use it for real inventory or claim
complete AWS API coverage.

For updates, regenerate from an explicitly approved released version and
repeat the same allowlist, content and public verification. Do not force-push
or automatically publish. If deployment fails, retain the verified release
archive and do not advertise an unverified demo URL. Roll back only to an
explicitly reviewed static branch revision or disable Pages with approval.

For the approved 0.2.7 candidate, record a sorted SHA-256 manifest of all 90
files outside the site tree. For example, after building a new directory:

    python3 -c 'import pathlib,hashlib,sys; r=pathlib.Path(sys.argv[1]); print("\n".join(hashlib.sha256(p.read_bytes()).hexdigest()+"  "+p.relative_to(r).as_posix() for p in sorted(r.rglob("*")) if p.is_file()))' /path/to/new-demo-directory

The hash list is verification evidence, not another published file.
The 0.2.7 site was published with separate approval on 2026-12-13 JST.
All 90 public HTTPS file hashes matched the reviewed candidate manifest.

WP5 development evidence: [0.2.7-wp5-candidate.sha256](0.2.7-wp5-candidate.sha256)
records the 90 paths and hashes from two identical local candidate builds.
It is not an allowlist replacement. The released site was independently
verified against these exact hashes; see ACCEPTANCE.md. Regenerate the
verification evidence for future reviewed renderer changes.

For the released 0.2.8 renderer, test_demo.py compares the same 90 paths against [the candidate manifest](0.2.8-candidate.sha256). All 90 HTTPS downloads matched these hashes on 2026-12-28 JST. The published 0.2.7 evidence remains separate.
