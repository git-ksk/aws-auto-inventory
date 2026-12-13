# 0.2.7 — Overview-first, classified offline design documents

**Status: frozen implementation and acceptance contract (2026-12-13 JST);
implementation, CI, security/compatibility acceptance and publication pending.**
Tracking: [#45](https://github.com/git-ksk/aws-auto-inventory/issues/45),
[milestone 7](https://github.com/git-ksk/aws-auto-inventory/milestone/7),
[PR #46](https://github.com/git-ksk/aws-auto-inventory/pull/46).

## 1. Decision and review record

Maintainer requested GPT-6.3 Astra Medium design, then explicitly requested
design freeze and repository reflection. The revised read-only design was
completed successfully by `gpt-6.3-astra`, reasoning effort `medium`, on
planning baseline `9ec0afdc6b9610240e162958aff2cb7e5195f84e`.
The recovered 25-section proposal (SHA-256
`2035539bba25a328f605d6c814541f25df33d8c6646298d7ff25461dd70a1230`)
supersedes the earlier [architecture proposal](https://github.com/git-ksk/aws-auto-inventory/issues/45#issuecomment-7663658512).
A separate reviewing assistant (not the Astra author) checked the recovered
proposal against report.py, the current design/security/distribution contracts,
upstream sample operation names and existing benchmark gates. This document is
the authoritative, consolidated decision, not a transcript or a claim of
passing tests. No additional Codex invocation was used. No independent human
review or second Codex review is claimed. Required implementation-side
independent reviews and exact-head CI remain mandatory.

Reference baseline: released [report-v0.2.6](https://github.com/git-ksk/aws-auto-inventory/releases/tag/report-v0.2.6);
upstream `c456f64255d55501ebad70bd8942590440d0826c`. Preserve
[DESIGN.md](DESIGN.md), [SERVICE_VIEWS.md](SERVICE_VIEWS.md),
[DESIGN_DOCUMENT.md](DESIGN_DOCUMENT.md) and [SECURITY.md](SECURITY.md) except
where this version explicitly revises presentation grouping. No collector,
new API calls, new resource profiles, runtime dependencies, servers, external
assets, inferred topology/identity, comparison changes, or automatic publishing.
The single-file standard-library renderer and existing CLI remain supported.

## 2. Design taxonomy (D01–D06)

Classify the subject of an observed input, not resource existence, ownership or
deployment location. Classification must be independent of shape, record count,
language, rendering mode, output mode and view budget. Use static exact
service/operation definitions, reviewed service defaults, explicit unknowns.
AWS references (not an official AWS design-document chapter standard):

- [AWS services by category](https://docs.aws.amazon.com/whitepapers/latest/aws-overview/amazon-web-services-cloud-platform.html)
- [AWS Documentation Overview](https://aws.amazon.com/documentation-overview/)
- [EC2 actions and resources](https://docs.aws.amazon.com/service-authorization/latest/reference/list_ec2.html)
- [Compute](https://docs.aws.amazon.com/whitepapers/latest/aws-overview/compute-services.html), [Storage](https://docs.aws.amazon.com/whitepapers/latest/aws-overview/storage-services.html)
- [IAM identifiers](https://docs.aws.amazon.com/IAM/latest/UserGuide/reference_identifiers.html), [S3 ListBuckets](https://docs.aws.amazon.com/AmazonS3/latest/API/API_ListBuckets.html)

The following are product-defined design domains, displayed only when relevant
inputs are present. SG is deliberately security; Lambda is compute. IDs and
order are stable across languages; metadata and diagnostics are auxiliary
groups, not resource domains.

| Order | ID | English | Japanese |
| ---: | --- | --- | --- |
| 10 | account | Accounts & Organizations | アカウント・組織設計 |
| 20 | network | Network | ネットワーク設計 |
| 30 | security | Security & Identity | セキュリティ・アクセス管理設計 |
| 40 | compute | Compute | コンピューティング設計 |
| 50 | containers | Containers | コンテナ設計 |
| 60 | storage | Storage | ストレージ設計 |
| 70 | database | Database | データベース設計 |
| 80 | operations | Operations, Monitoring & Governance | 運用・監視・ガバナンス設計 |
| 90 | backup | Backup & Recovery | バックアップ・復旧設計 |
| 100 | integration | Application Integration | アプリケーション統合設計 |
| 110 | analytics | Analytics | 分析設計 |
| 120 | ai-ml | AI & Machine Learning | AI・機械学習設計 |
| 990 | unclassified | Other & Unclassified Results | その他・未分類の取得結果 |

### Exact initial operation registry

| service | operation | domain | kind ID | Order within domain | English / Japanese |
| --- | --- | --- | --- | ---: | --- |
| ec2 | describe_vpcs | network | vpc | 10 | VPC / VPC |
| ec2 | describe_subnets | network | subnet | 20 | Subnet / サブネット |
| ec2 | describe_route_tables | network | route-table | 30 | Route table / ルートテーブル |
| ec2 | describe_security_groups | security | security-group | 10 | Security group / セキュリティグループ |
| ec2 | describe_instances | compute | instance | 10 | EC2 instance / EC2インスタンス |
| ec2 | describe_volumes | storage | volume | 10 | EBS volume / EBSボリューム |
| iam | list_roles | security | iam-role | 20 | IAM role / IAMロール |
| lambda | list_functions | compute | lambda-function | 20 | Lambda function / Lambda関数 |
| s3 | list_buckets | storage | s3-bucket | 20 | S3 bucket / S3バケット |
| rds | describe_db_instances | database | db-instance | 10 | RDS DB instance / RDS DBインスタンス |

Reuse the existing six DesignKind IDs/order relationships; one declaration
must supply both classification and optional specialized profile references,
without contradictory duplicate definitions. The four additional kinds are
classification only, not new specialized profiles.

Reviewed initial defaults (scope limited to the listed operation pairs,
verified present in the pinned upstream sample definitions):

| Service | Domain | Reviewed operations using service-level group |
| --- | --- | --- |
| iam | security | list_users, list_groups |
| lambda | compute | list_versions_by_function |
| s3 | storage | get_bucket_location |
| rds | database | describe_db_clusters |

Precedence: recognized metadata path; unclassifiable input path -> diagnostics;
exact (service, operation) override; explicit exclusion/ambiguity -> unclassified;
reviewed service-default operation -> service group; otherwise unclassified
under original service. No EC2-wide default, string-pattern or response-shape
heuristic. The EC2 API namespace spans network, security, compute and storage.
Never display the catch-all "Amazon EC2 / VPC" as a design chapter. Unknown
operations of a known service remain explicitly unclassified (not errors);
other AWS service/operation mapping candidates are future reviewed additions,
not a prerequisite or a promise of full AWS coverage. Do not add API calls.

## 3. Scope, observation, counts and diagnostics (D07–D08)

CaptureScope is (selected root, account, scan region, scan stamp) from existing
validated input paths; absent values stay absent internally and are labeled
unknown in UI. Keep the current single-snapshot selection and rejection of
multiple scan timestamps for one Organizations account. Distinct accounts,
regions, stamps and source files are not merged, even for equal IDs/values.

Separate capture region from documented API scope and observed location:
IAM list_roles/list_users/list_groups may be labeled global in the supported
AWS context; keep each observed capture in its original region. S3 ListBuckets
is an account bucket-list operation; collection region is not a bucket's
location. Preserve observed BucketRegion and other values, without inferring
them; do not mark all S3 or all IAM operations global indiscriminately. No
synthetic global region or deduplication.

Record counts are optional and only from validated operation-specific selected
arrays or known response paths, with exact existing shape checks independent
of view acceptance. EC2 reservations require the existing verified instance
traversal; no guessed counts from arbitrary arrays. An explicitly empty
recognized result is zero *observed records in that result*, not an absence
claim. Unknown shape, invalid data or unvalidated count is unknown, not zero.
Do not total unlike resource types or infer completeness from NextToken or
missing output. Distinguish input file count, diagnostic count, observed
record count and filtered file count. Never erase envelope siblings.

Known-path diagnostics retain the subject group and are linked from a global
diagnostic summary; unclassifiable paths have a dedicated diagnostic group.
Metadata stays at the observed organization/account level, never becomes an
invented resource. Each source article/diagnostic has exactly one primary
group and one canonical occurrence per report. Summary links may reference it
but must not duplicate the payload.

## 4. Common planning model and stable navigation (D09)

Maintain the existing Entry and original input order. Allocate stable
`file-N` IDs by original entry ordinal before classification or sorting;
preserve `record-{article_id}-{zero_based_ordinal}` when the target exists.
Do not emit record links to unavailable markup. ID stability is for identical
inputs, not across input changes or a resource-matching contract.

Use immutable bounded classification and grouping metadata (conceptual
CaptureScope, SubjectClass, ViewPlan, SourcePlan, GroupPlan, DocumentPlan,
PagePlan). SubjectClass stores domain, kind or service, basis, original
service/operation and scope-note ID. ViewPlan separately stores actual display
mode (design/service/records/matrix/generic/raw/diagnostic), fallback reason
and optional observed count. No retained duplicate parsed trees or source
JSON, and no per-page reparse of all inputs. Reuse existing view fragments
and baseline reservations before optional enhancements; preserve allocation
in original input order. Classify once per source before view acceptance.

Hierarchy: account / scan region / snapshot / domain / kind-or-service /
source file / observed record. Organization/account metadata precedes its
children; invalid-path diagnostics at the known scope. Group by scope +
domain + group type + kind/service key (metadata level or diagnostics key
where relevant). Group repeated headings within scope; never merge scopes.
Order by source account/region/stamp, domain order, kind order, service and
source path, with original record order; language-independent. Keep
source/API/path, typed values, error state, exact field provenance and
technical labels accessible, including print and no-JS.

Single HTML retains the standard full-report path, with an overview visible
in normal document flow on mobile (no mandatory nested scroll). Offer
bounded expandable groups, direct record links where all fit, and a complete
kind/file-list fallback otherwise. Restore hidden hash targets/record view
when possible; retain keyboard links, reset, filter and print behavior.
Group IDs and chapter anchors deterministic from the common plan, without
user-controlled filenames/URLs.

For the current Single fictional fixture, expected chapters are:
Tokyo network (VPC/subnet/route), security (SG/IAM), compute (EC2/Lambda),
storage (65-record EBS matrix/S3), database (RDS); US East network (empty
VPC) and storage (EBS with full envelope). The matrix, empty result and
generic sheets stay in their domains. No duplicate catch-all EC2/VPC
chapter. This is a test expectation, not an observed 0.2.7 result.

## 5. Static multi-page mode (D09, D14–D15)

Existing `-o/--output FILE.html` unchanged; add mutually exclusive required
`--output-dir NEW_DIR`. Default language remains en. No automatic switch
or overwrite. Same shared classification, allocation and article renderer;
partition only after global planning. One detail page per scope + kind or
service group, including metadata and diagnostic groups. No one-page-per-
resource. Generated flat names `p-00001.html` etc. plus `index.html`.
Stable relative group/source/record links and return-to-overview breadcrumbs;
no URLs derived from input values. Every source reachable through one
primary page, including generic/unknown/diagnostic/empty input.

Index provides complete static cross-page group discovery and diagnostic
links (or a clearly linked complete diagnostic listing), not cross-page
configuration-value search. No additional index search control required
in this version; browser find and normal links suffice. Detail search,
filters, copy and print are page-local and visibly labeled with current
page and global file scope; index print is overview only. Single HTML
retains full-report search/filter/copy and complete-report printing
(subject to existing active filter scope and compact limitations). No
cross-page full-text index or automatic second complete HTML export.
All source data reachable with JS disabled; no server, network or file://
fetch. Reuse CSP and existing escaping/keyboard/no-JS contracts.

## 6. Budgets, failure and performance (D10–D13, D16)

Keep existing input, JSON, output and view limits in report.py unchanged:
10,000 inputs/30,000 tree entries/depth 8; 16 MiB per input/64 MiB aggregate;
1,000,000 structural tokens per JSON, depth 80, 32 Mi characters pretty JSON;
128 MiB complete output; 128 KiB structured source, 256 nodes/128 KiB generic
view, 250 record-list limit, 4,096 nodes/512 KiB record view, aggregate
24,000 derived nodes/8 MiB. Lazy source 2 MiB, 50,000 values, 50/page,
one active tree, 2,000 rows. Direct record links 25/source, 500/report
across all pages (including index). No per-page budget reset or duplicate
direct link allocation. Count complete UTF-8 output including each copy
of CSS/JS/CSP, escaping, overview, page shells, diagnostics and links.

Freeze these new *acceptance targets*, not measurements: 500 detail pages
plus one index; 128 MiB aggregate UTF-8 output (not per page); at most
1 MiB/4,096 derived nodes of additional optional overview from the remaining
8 MiB/24,000 derived budget; initially expand at most eight scopes. Mandatory
minimal structural navigation (one group link, source article/heading,
return link and source reachability) is base document structure, bounded
by input/group/page counts and full output bytes, not a second derived-view
allowance. Account for optional grouping expansions, record links and
repeated optional content in shared derived budget; no double charging
or moving optional markup into the base. Record actual DOM separately
from charged derived nodes. No new resource/DOM capacity claim.

Global plan before partition; preserve legacy per-source reservations.
Shrink optional overview before dropping accepted structured data, keep
complete minimal links, then existing service/generic/matrix/raw fallbacks.
All ordinary modes retain classification. **Explicit D13 exception:** for
single HTML only, the existing exact final legacy compact byte boundary
takes precedence over new visible grouping/anchors. If necessary, retain
the existing byte-compatible compact representation and warning; internal
classification is unchanged, no misleading substitute domain, source JSON,
diagnostics and provenance remain complete. This is the only permitted
classification-display exception; do not lower existing capacity or change
legacy exact-boundary tests. Multi-page mode fails explicitly if page cap,
aggregate byte cap or complete minimal reachability cannot be met; never
silently omit, split to bypass a limit or fall back to single output.

Existing three performance fixtures (1,000 baseline files, 200 structured,
96 mixed) and all current gates retained. Add both output-mode measurements
on the same fixture; multi verifies union of page article sets and counts
instead of pretending all inputs appear on one page. Mixed expected grouping
56 detail pages (not measured). Generation <=15 s, total HTML <=40 MiB,
Python peak RSS <=512 MiB, load <=20 s, search/reset/first lazy expansion
<=3 s where applicable; both engines, index and representative largest/
structured/generic pages. Preserve existing single-mode coverage and exact
search assertions. Additional relative acceptance on same host/input/tools,
median of three runs and record all results: single bytes <=110% baseline
+64 KiB, generation <=125% +250 ms, RSS <=120% +16 MiB; multi generation
<=200% +500 ms, RSS <=125% +32 MiB. Both absolute and applicable relative
gates required; no post-hoc weakening. Use existing hosted CI workflow,
no heavyweight local runs by default. These are synthetic regression
criteria, not universal device or maximum-input guarantees.

## 7. Output safety and completion (D17)

Keep existing stable-local-filesystem threat model. Validate input and
output parent/resolution/identity, reject any existing output leaf
(including empty directory or dangling symlink) and output inside input;
allow stable parent aliases. Recheck before writes, use checked absolute
destination, exclusive new directory (POSIX 0700), exclusive generated
files (0600). Never overwrite, traverse input-controlled names or remove
unrelated paths. Reject changed aliases. No live collection or credentials.

Plan page count and reachability before creating destination. Render/write
one page at a time, check cumulative actual bytes (including planned
index) before each write; do not retain all rendered pages or require
a second full render. Stage the index privately inside the newly created
directory and charge its bytes once. After all detail pages and link
integrity checks, publish index atomically without replacement using
same-directory hard link from the exclusively created staging file, then
remove only that staging file. If the filesystem cannot support atomic
no-replace publication, multi-page generation fails explicitly; do not
silently use a replacing rename. Existing single HTML remains available.
No crash-durability claim. On failure return 1, report incomplete output
and possible leftovers; a cleanup failure after index publication must be
reported, not claimed as a successful clean artifact. Never blindly
recursively delete an output tree. Test hard-link capability and failure
paths, including unsupported filesystems, collisions and partial writes.
Keep restrictive CSP, escaped untrusted text and zero external requests.

Exit 0: complete report with no diagnostics (metadata-only warning
preserved); 2: complete report with diagnostics or no JSON entries;
1: generation/I/O/safety/limit failure. Existing argparse argument-error
contract unchanged. Unknown classification alone is not a diagnostic.

## 8. Demo, distribution (D18)

Fixed fictional fixture only, using shared product generator. Retain the
existing eight root files and four single HTML URLs; add four fixed
directories single-en, single-ja, organization-en, organization-ja with
their generated index and detail pages. Explicitly enumerate *all* exact
relative regular-file paths from reviewed fixed fixture in a checked-in
allowlist; reject symlinks, arbitrary input, extra/missing paths. No broad
directory wildcard. Two independent builds must match byte for byte;
record all SHA-256 values and verify actual public bytes/links/notices
after separately authorized publication. No actual inventory or source
scan files. Update SECURITY.md and demo/README.md in WP5 with the exact
reviewed list; until then the existing eight-file publication boundary
remains in force. No new publication workflow. Retain six-file standalone
ZIP and Python 3.9 compatibility; add smoke for both CLI forms, link
integrity, output collisions and absence of external dependencies.

## 9. Frozen acceptance and work packages

WP1: this design freeze and cross-author assistant review. WP2: shared
classification/plan, exact registry/unknown handling, separate profile
attributes and budget/compact regression. WP3: single overview, group
links, diagnostics, global notes, keyboard/filter/hash/print. WP4: static
multi pages, partition, output safety, budget, page scope and link tests;
independent security/compatibility review. WP5: fixed demo, distribution
and docs; no deployment. WP6: integrated acceptance, exact-head CI and
independent final review before explicit merge/release approval. 0.3.0
comparison PR #12 follows accepted 0.2.7, not part of this work.

- Basic task matrix: 6 existing kinds x 2 input layouts x 2 languages x
  2 engines x 2 widths (390/1280) = 96 released baseline cases; 192
  candidate cases per JS-enabled/disabled mode including both output
  forms; 480 total. Keyboard embedded, compare same source. No mandatory
  inner scroll or page-level horizontal overflow at 390px, no broken
  links/duplicate IDs/exceptions/outbound requests; ordinary kind arrival
  one action and non-first record normally <=2, no direct-link regression;
  return to index one action.
- Classification T01–T26: Tokyo 65 EBS matrix, US East empty VPC and
  full-envelope EBS; IAM/S3/RDS/Lambda; specialized-zero, unsupported
  shape, zero derived budget, raw; unknown EC2, unknown service, same
  operation different service; known-path bad JSON, invalid path;
  same-scope S3/EBS and SG/IAM one domain heading; distinct regions and
  accounts; IAM global multi-capture, S3 location caveat; metadata-only,
  language parity, output-mode parity and exact legacy compact boundary.
  Also assert five default operation pairs, unknown-operation exclusions,
  recognized zero vs null/missing, same-account multi-stamp rejection
  and different-account stamp isolation. Cover both modes/languages/
  engines and no-JS via shared fixtures rather than an unnecessary full
  Cartesian product of all extra assertions.
- Boundaries: 24/25/26 source and 499/500/501 report direct links;
  249/250/251 records; 499/500/501 detail pages; derived 24,000 nodes/
  8 MiB and total 128 MiB exact boundaries; no remaining overview budget;
  large early/small later reservation; partial direct-list fallback;
  10,000/10,001 inputs; identical input under partition/language changes;
  repeated shell bytes, and existing exact compact boundary. No omissions
  or page-budget multiplication.
- Data fidelity: one primary source/article each (summary links excluded);
  exact source path, JSON path, type, literal and order across all pages.
  Cover numbers/exponents/negative zero, null/false/empty/missing, deep
  and unknown fields, Unicode, duplicate IDs across scopes, wrapper
  siblings. Preserve original JSON copy, file filter/search and no-JS.
- Security: existing/symlink/aliased/inside-input paths, parent change,
  collision/failed write/index commit/unsupported link, POSIX permissions,
  hostile strings and filenames, malformed/duplicate-key JSON, unsupported
  extension, empty/metadata-only, CSP and no external traffic. Retain
  all existing tests and required checks; update only obsolete layout
  expectations, never weaken prior fidelity or security assertions.
- Performance: all three fixtures, criteria in section 6, actual output
  and browser measurements; no new workflow.
- Actual A4 PDFs: minimum 32 Chromium samples (6 kinds x 2 languages x
  2 forms =24; overview 2 layouts x 2 languages=4; Organizations
  filtered and generic/diagnostic mixed each x2=4). Inspect extracted
  content and rendered pages, full EBS matrix, empty VPC, clipping,
  headings, global notes, scope and provenance. WebKit print CSS/state
  separately. No physical printer guarantee.

All D01–D18 decisions above are frozen; the exact reviewed demo manifest
is a WP5 deliverable, and performance/limits are unmeasured gates. A
failure requires investigation and explicit design amendment rather
than silently changing a threshold. No runtime implementation, tests,
benchmark, live AWS, merge or publication was performed for this freeze.
