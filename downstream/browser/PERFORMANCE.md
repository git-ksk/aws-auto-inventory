# MVP performance acceptance (synthetic)

Before executing the benchmark, set this representative target: 1,000 distinct API result files, 20 records per file (20,000 fictional records), spread over 2 regions. These are records, not a claimed count of real AWS resources. The fixture contains nested JSON, tags, Japanese text and varying settings. Use a temporary directory; never upload the generated inventory.

Shared benchmark gates (headless browsers): generation <= 15 s, output <= 40 MiB, browser file:// load <= 20 s, search and reset <= 3 s each, Python peak RSS <= 512 MiB where measurable. Require exact file/card counts and exact search match count. Record actual input/output bytes, generation, open/search/reset duration, Python peak RSS, browser version, OS and machine memory. Browser RSS is not measured by this harness. Do not treat these targets as universal hardware guarantees or maximum supported snapshot size. Starting with 0.2.4, the existing Downstream CI runs both performance fixtures after browser functional tests using the same pinned installation and unchanged gates. GitHub-hosted timing varies; failures require investigation and are not silently retried or relaxed. Historical Mac measurements remain evidence for that host only.

The canonical CI entry point is npm run ci from downstream/browser after npm ci and installing both pinned browsers. Individual npm run benchmark and npm run benchmark -- --structured invocations remain available for targeted diagnosis; default to hosted CI for heavy runs.

## First measured run (2026-12-12)

Mac arm64, 16 GiB RAM, Python 3.14 (local default), Playwright 1.65.2. Input 5,859,080 bytes; output 13,624,339 bytes. Generation 1,062 ms; Python peak RSS 131,661,824 bytes.

| Engine | Version | Open ms | Search ms | Reset ms |
| --- | --- | ---: | ---: | ---: |
| Chromium | 159.0.8154.6 | 1623 | 105 | 1507 |
| WebKit | 27.2 | 1139 | 86 | 863 |

All predefined gates passed. One run, synthetic data only. Browser memory and larger/max-limit workloads were not measured.

## Resource-boundary remediation regression (2026-12-12)

First post-fix run under heavy concurrent host load: generation 4,619 ms; Chromium open 4,715 ms, search 255 ms, reset 6,214 ms (FAIL against the unchanged 3 s reset gate); WebKit not reached. The host load average was above 60 when inspected immediately afterward. No other workload was stopped. After avoiding unnecessary search work and redundant visibility writes, rerun on the same host passed all existing gates:

- Input 5,859,080 bytes; output 13,624,383 bytes; generation 1,049 ms; Python peak RSS 131,710,976 bytes.
- Chromium 159.0.8154.6: open/search/reset 1,931/128/1,558 ms.
- WebKit 27.2: open/search/reset 1,591/90/858 ms.

No thresholds were changed; host conditions differed between runs. These results do not isolate a causal speedup or establish maximum-load behavior.

## 0.2.0 structured-view initial measurements

Same pre-existing gates, plus the predeclared 200-file / 4,000-parameter structured fixture in STRUCTURED_VIEWS.md. Mac arm64 16 GiB. Both gates passed without changing limits. Baseline complex arrays exceed the per-entry structured node budget, so this measurement covers raw fallback at scale, not a fully structured 20,000-record report.

| Fixture | Input bytes | Output bytes | Generation ms | Python peak RSS bytes |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 5859080 | 13805437 | 2320 | 132694016 |
| Structured (200/200 views) | 132204 | 834964 | 125 | 30441472 |

| Fixture | Browser | Open ms | Search ms | Reset ms |
| --- | --- | ---: | ---: | ---: |
| Baseline | Chromium | 2231 | 103 | 1671 |
| Baseline | WebKit | 1412 | 89 | 864 |
| Structured | Chromium | 96 | 42 | 72 |
| Structured | WebKit | 218 | 48 | 162 |

Versions: Chromium 159.0.8154.6, WebKit 27.2. Both fixtures matched exactly one search result. Browser RSS not measured. Reproduce with npm run benchmark and node benchmark.mjs --structured.

## Remediation rerun

Existing gates unchanged; additional lazy expansion gate <=3 s specified in STRUCTURED_VIEWS.md before execution. Baseline input 5,859,080 bytes, output 13,971,437 bytes, generation 2,121 ms, Python peak RSS 133,300,224 bytes. Chromium open/search/reset 1,729/91/1,636 ms, lazy first record 668 ms; WebKit 1,377/98/878 ms, lazy first record 137 ms. First/last record and only one active lazy tree verified. Structured fixture input 132,204 bytes, output 839,964 bytes, generation 126 ms, Python peak RSS 30,801,920 bytes; Chromium open/search/reset 97/43/72 ms; WebKit 221/47/160 ms; all 200 structured views. All gates passed, same Mac/browser versions, synthetic data only.

## 0.2.5 mixed service-view gate (predeclared; executed)

Reuse benchmark.mjs and its existing thresholds; add a mixed-service mode
to the same npm run ci entry point, not a separate workflow. Synthetic
Organizations: 4 fictional accounts, 2 scan regions per account, all 6
profile operations once per account/region (48 eligible files, 3 records
per file, 144 observed records), 48 unrelated small generic API files.
Alternate full response envelopes and selected arrays; include representative
route destinations/targets, SG peer kinds, EC2 reservation/interface data,
EBS attachments, nested unknown fields and envelope siblings. The fixture
must fit the existing 24,000-node/8 MiB shared derived limits without
relaxing them. Require 48 complete service-aware views, 48 complete generic
views, 96 source files, exactly one global search match and accessible
record/detail, print and raw source; no fallback for these ordinary shapes.
Compare same inputs with 0.2.4 (baseline source and measurement recorded in
acceptance evidence); a profile cannot consume another file's baseline
allocation. Also retain the existing two benchmark fixtures and 250-volume
boundary and targeted forced-budget rollback tests. Gates unchanged:
generation <= 15 s, output <= 40 MiB, load <= 20 s, search/reset <= 3 s,
Python peak RSS <= 512 MiB, both engines. Measured acceptance follows.

### Exact fd1eccce hosted CI (48945313937)

| Fixture | Generation ms | HTML bytes | Python peak RSS bytes | Chromium open/search/reset ms | WebKit open/search/reset ms |
| --- | ---: | ---: | ---: | --- | --- |
| Baseline 1000 files | 1261 | 14123276 | 97300480 | 2847/87/2245 | 1496/104/933 |
| Structured 200 files | 149 | 1319998 | 36179968 | 480/70/165 | 438/65/261 |
| Mixed 96 files | 262 | 1846304 | 34213888 | 485/59/107 | 387/54/159 |

All fixed gates passed. Mixed: 48 enhanced + 48 generic views. Guarded local
same-input comparison on Mac (job 106; one targeted run, not a statistically
controlled benchmark or a substitute for hosted CI): 0.2.4 vs fd1eccce,
96 static complete files both; generation 147 vs 286 ms, bytes 1217042 vs
1846304, RSS 33308672 vs 39682048 bytes, Chromium open/search/reset
127/43/74 vs 302/37/79 ms, WebKit 375/60/144 vs 523/31/134 ms.
Increased bytes/load are expected costs of richer presentation; no claim of
performance improvement. Both stay inside fixed limits. No browser RSS measured.
