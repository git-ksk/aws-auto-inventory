# Offline browser acceptance

Separate test-only Node.js dependency, pinned with package-lock.json. The report itself requires neither Node nor Playwright.

    cd downstream/browser
    npm ci --ignore-scripts
    npx --no-install playwright install chromium webkit
    npm test
    npm run benchmark

Linux CI installs browser system dependencies with Playwright's --with-deps option. Browser downloads and dependency installation require internet access, but the generated report is opened with file:// in offline browser contexts and HTTP(S) attempts are detected and blocked. The tests use fictional input only; no AWS credentials, real inventory, or report artifacts are uploaded.

Functional coverage: Chromium and WebKit, English/Japanese, exact rendered JSON values, unknown service, four combined filters, search, clipboard-denied selection fallback, keyboard focus, print styling, hostile JSON strings, no detected HTTP(S) requests, and readability with JavaScript disabled. Chromium additionally verifies native clipboard write/read and generates an A4 PDF in memory. Actual physical printing and native WebKit clipboard success are not verified. Set REPORT_BROWSER=chromium or REPORT_BROWSER=webkit for isolated troubleshooting. See PERFORMANCE.md for separate local scale targets and results.

Playwright 1.65.2 was selected to reuse the installed matching local browser revisions; npm audit returned zero advisories at initial installation on 2026-12-12. This is a point-in-time result, not a guarantee.


## 0.2.7 acceptance

The existing hosted CI entry point also runs the pinned 0.2.6 same-input
comparison on all three fixtures (three runs per output form, fixed relative
and absolute gates), verifies the union of multi-page sources and exact
search matches, and executes the 480-case navigation/source matrix and
36 actual Chromium A4 PDF text checks (including four empty-VPC samples). `pdftotext` is required (Poppler);
missing tools fail rather than skip. Hosted CI installs Poppler and Noto CJK fonts from the runner distribution repositories; these are test-only OS packages, not renderer or archive dependencies. `baseline.mjs` fetches only the
public immutable release commit if absent, verifies its renderer SHA-256
before executing it on fictional fixtures, and does not check it out.
Browser contexts remain offline. No artifacts are uploaded.

For a targeted locally guarded run, `npm run acceptance:027` uses both
engines; optionally set `INVENTORY_PDF_EVIDENCE` to a new private
directory to retain synthetic PDFs for visual inspection. Do not run
heavy local browser tests concurrently with other heavy jobs.


The final-review remediation additionally checks anchor hash and viewport
arrival, preserves baseline direct record links, verifies all 65 printed EBS
IDs and the filtered account exclusion, exercises IAM/S3 scope notes and
measures first lazy expansion in multi-page output.
