# Public synthetic HTML demo (0.2.3)

This demo is part of the unofficial downstream renderer, not a live AWS environment.
The generator uses only fixed fictional Python literals and the reviewed renderer.
It accepts a new output directory, never an inventory input path, does not call AWS
or use real credentials, and performs no deployment. It intentionally does not
publish the source snapshot JSON files, logs, repository contents, caches or secrets.

## Build and verify

From a clean, explicitly reviewed release commit:

    python3 downstream/demo/build_demo.py /path/to/new-demo-directory

The output must consist of exactly eight regular files:
`.nojekyll`, `index.html`, `single-en.html`, `single-ja.html`,
`organization-en.html`, `organization-ja.html`, `LICENSE`, `NOTICE`.
Check independent builds for byte equality; the report data and visible notices
are tested against the fixed synthetic fixtures in test_demo.py. The reports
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
index, all four reports, source version, notices, and downloaded hashes before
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
