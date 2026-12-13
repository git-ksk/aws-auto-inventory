# 0.2.6 — Resource-oriented AWS configuration design document

**Version note:** This is the released 0.2.6 contract. The frozen [0.2.7 design](DESIGN_DOCUMENT_027.md) supersedes its navigation/grouping decisions while retaining its profile and fidelity contracts.

Tracking: [#42](https://github.com/git-ksk/aws-auto-inventory/issues/42),
[milestone 6](https://github.com/git-ksk/aws-auto-inventory/milestone/6).
Approved direction: GPT-6.3 Astra Medium read-only architecture plan on
main 82046c0; maintainer authorized planning and implementation.
This contract extends SERVICE_VIEWS.md, not the collector or the generic
renderer. 0.2.5 (13bee859) is the released same-input comparison baseline.

## Objective and scope

Read the document without knowing API names or JSON structure. Prefer
resource kinds and actual engineering questions over API/file headings.
Deepen the existing six optional profiles; do not add APIs, mandatory
mappings, cross-file joins, inferred ownership/topology, collection,
architecture diagrams, dependencies, workflows or comparison features.
After acceptance integrate into comparison PR #12; do not modify it here.

## Document hierarchy and identity (frozen)

Account (unknown explicitly) / scan region / design domain / resource kind /
observed record. Keep snapshot provenance at the file/record level;
do not merge inputs just because account, region, name or ID is equal.
Design domains are presentational, not AWS ownership or deployment claims:

| Order | Domain (en / ja) | Resource kinds (en / ja) |
| --- | --- | --- |
| 1 | Network / ネットワーク設計 | VPC / VPC; Subnet / サブネット; Route table / ルートテーブル |
| 2 | Security / セキュリティ設計 | Security group / セキュリティグループ |
| 3 | Compute / コンピューティング設計 | EC2 instance / EC2インスタンス |
| 4 | Storage / ストレージ設計 | EBS volume / EBSボリューム |

Keep original input ordering for allocation and canonical data.
If display order differs, keep stable file/record anchors based on original
article ID and observed ordinal, never on an identifier or Name tag.
Navigation groups only accepted optional service projections; generic,
metadata, errors, unsupported shapes, retained matrices and rejected
projections keep their original generic path and explicit fallback context.
Do not label a capture as a complete resource inventory.

Headings: observed Name tag first, then exact captured identifier, then
stable record ordinal. Name is usable only when exactly one Name tag
exists in an array of objects, Value is a nonempty string, length <=120,
no control characters or leading/trailing whitespace. Duplicate Name tags
(even identical), malformed, whitespace-only or too-long values do not
provide a heading name. Same names/IDs across distinct records stay
distinct via source file and ordinal. An unusable identifier falls back
to ordinal; accepted capture still requires the existing nonempty string ID.
Raw keys/values including all rejected names remain intact. Quote displayed
strings to preserve boundary distinctions and escape hostile input.

API, input path, snapshot and exact JSON paths remain accessible as
supplementary provenance, including no-JS and print. Ordinary design
headings do not contain API spelling; generic fallback retains technical
headings. Global search/filter/copy/print remain FILE-scoped; direct record
navigation is selection, not a new filter or collection action. Do not
make a visible resource link point to a hidden record without restoring
its record selection and appropriate view; preserve ordinary links/no-JS.

## Bounded navigation and fallback

Keep existing source, node, per-file and total derived-view limits,
complete-matrix eligibility and exact compact capacity. Establish 0.2.5
allocation in original input order before optional additions. Navigation
must consume available derived budget along with its accepted view;
no reordering of allocation or unbounded metadata cache. Limit direct
resource links to 25 per source file and 500 per document, additionally
charged to unchanged per-file/aggregate byte and node limits. If a file's
complete link list cannot fit, use one resource-kind/file link and existing
paginated record list, with an explicit localized note. No partial list
that implies completeness. If optional document taxonomy/markup cannot fit,
fall back to complete 0.2.5 navigation/view as a transaction; raw/compact
fallback still works. Do not materialize duplicate record markup or
retain all parsed inputs in memory. Keep header/print scope, keyboard,
no-JS and search semantics; only accepted views supply specialized links.

## Table contracts (en / ja)

Design names are observed-field groupings, not guaranteed collection fields.
Keep all unknown fields and exact path/literal coverage, including wrapper
siblings, duplicate tags, lexical numbers and missing vs null/false/empty.
A repeated row is one observed array element, not a cross-product.
Never infer defaults, reachability, permissions or associations.

| Kind | Primary sections in reading order | Natural table content |
| --- | --- | --- |
| VPC | Basic configuration / 基本構成; Address design / アドレス設計; Observed DNS / 取得済みDNS設定 | ID, state, tenancy, default flag; primary CIDR; association CIDR/ID/state; DNS only if captured |
| Subnet | Placement / 配置; Address design / アドレス設計; IP assignment / IP割当 | VPC, AZ, AZ ID; IPv4 CIDR/count; IPv6 CIDR association; assignment flags, not reachability |
| Route table | Basic configuration / 基本構成; Associations / 関連付け; Routes / 経路一覧 | ID, VPC; subnet/gateway/association/main/state; destination/target/state/origin, all observed variants |
| Security group | Basic configuration / 基本構成; Inbound rules / インバウンドルール; Outbound rules / アウトバウンドルール | Group name/ID/VPC/description; protocol, range or ICMP type/code, source OR destination, per-peer descriptions with original membership |
| EC2 instance | Basic configuration / 基本構成; Network / ネットワーク; Storage / ストレージ; Security/IAM/IMDS / セキュリティ・IAM・IMDS設定; Operations / 運用設定 | type/state/AMI/placement; ENI/IP/SG IDs; device/volume/status/deletion; IAM profile and metadata settings |
| EBS volume | Basic configuration / 基本構成; Performance / 性能; Encryption / 暗号化; Attachments / アタッチ先 | type, GiB, AZ/state; IOPS and MiB/s; encryption/KMS; instance/device/attachment state/delete-on-termination |

Each ends with observed tags and remaining settings when present.
Use exact API/path-scoped labels and units. Unrecognized or malformed
subtrees retain complete generic detail. Compact known table cells
may simplify scaffolding only if original grouping and exact path/literal
evidence remain recoverable. No guessed pairings or port defaults.
Use shared declarative taxonomy/section/table model, not service-specific
HTML/JS. Single-resource scalar settings use readable key/value sheets;
repeated objects use natural columns, mobile stacked rows, same DOM.
Print all selected complete sheets, including residual/provenance.

## Work packages and acceptance

1. Freeze contract, version plan and taxonomy/heading foundations.
2. Integrate resource-oriented document hierarchy, bounded direct links,
   resource-type navigation/filter labels and supplemental provenance.
3. Refine tables in three groups: VPC/subnet, route/SG, EC2/EBS.
4. Acceptance: same synthetic input against report-v0.2.5. Include
   multi-account/region/snapshot, duplicate IDs/Names, malformed tags,
   unsupported captures, missing/null/empty/unknown, residuals, hostile
   keys, dense 250-volume matrix and forced navigation budget rollback.
   For each of 6 resource kinds × 2 languages × 2 engines × 2 widths,
   answer explicit configuration questions from primary navigation and
   displayed fields, record actions/time and actual screenshots. Require
   48/48 correct, and no additional navigation actions for normal tasks;
   compare direct access for non-first record and large-list fallback.
   Actual A4 PDF: no clipping, orphaned section headings, broken ordinary
   rule groups, missing values or ambiguous source. Record sampled evidence
   and compare same-input previous layout; no claim based solely on CI.
   Verify keyboard, no-JS, hash/direct links, filters/search, full JSON
   copy and selected-file print scope. Compare exact leaf paths and literals
   in complete tables, including typed empty values and residuals.
5. Existing Downstream CI only: unit, Python 3.9, Moto, archive, pinned
   security and offline Chromium/WebKit, all existing scale gates and
   250-volume boundary. No gate reductions. Local targeted visual tests
   through host Resource Guard/Pueue. Independent Astra Medium review
   of hierarchy, allocation, semantic correctness and material changes.
   Explicit approval required before merge/publication.

The main CI 48954273048 initially failed at Microsoft apt HTTP 403 during
runner dependency preparation, not in tests. Identical workflow rerun
attempt 2 passed; no gate or installation bypass. No live AWS, CloudShell
or physical-printer certification. Visual scope is sampled.

### First table refinement: VPC and subnet

Preserve the exact released profile in the reserved allocation; optional
design sections must own exactly the same keys and use validated shared
table definitions. Split subnet placement, address and assignment;
VPC address and captured DNS/DHCP sections. Use bilingual exact-path
CIDR and association-state labels (never confuse association state with
resource state). Do not infer missing DNS settings or reachability.
When a nested table's selected columns cover every leaf of a nonempty
ancestor, retain its structural evidence once in the related cell's
technical detail rather than presenting an artificial extra-settings
column. Preserve genuine residuals and their structural context.
Repeated original-key labels and identical nested titles are visible in
technical mode and without JS, indexed for search and retained in the
same DOM; no value or unknown field is hidden by this rule.

AWS field references checked for this stage:
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Vpc.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Subnet.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_VpcCidrBlockAssociation.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_VpcIpv6CidrBlockAssociation.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_SubnetIpv6CidrBlockAssociation.html

### Second table refinement: route tables and security groups

Use the same optional sections and exact-path field vocabulary. Separate
association, routes, and observed VGW propagation; show the actual
association destination variants, Main flag, association state and ID
without inferring implicit associations. Route destination/target variants
remain distinct and may coexist; keep raw state and creation origin.
No effective reachability inference. Inbound and outbound use separate
source/destination columns; retain protocol and port/ICMP explanations,
peer array boundaries, individual descriptions, account and VPC IDs,
unknown fields and malformed values. Duplicate friendly/original keys
are condensed only with exact-path vocabulary; raw keys remain searchable
and visible in technical mode/no-JS. No flattened cross-product.

Field references:
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Route.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_RouteTable.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_RouteTableAssociation.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_IpPermission.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_UserIdGroupPair.html

### Third table refinement: EC2 and EBS

EC2 presents basic configuration, network, storage, security/IAM, IMDS,
operations and tags. ENI tables group interface identity/state, placement,
observed addresses and per-interface security groups without joining
records or merging array members. Keep interface vs volume attachment
state and deletion-on-termination distinct. IAM profile ID/ARN are not
inferred roles; IMDS change state, token requirement and endpoint values
remain distinct, with no inferred effective settings. EBS separates basic
configuration (type, GiB, zone/state), performance (IOPS, MiB/s), encryption
and attachment. Attachment targets may include instance IDs or observed
AWS-managed resource ARN/service principal, including null instance/device;
do not infer ownership, defaults, permissions or effective state.
Known object labels are exact-path only; original keys remain searchable
and technical paths available. Existing reservation and matrix fallback
are unchanged. No new collection or runtime dependencies.

Field references:
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Instance.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_InstanceNetworkInterface.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_InstanceMetadataOptionsResponse.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_EbsInstanceBlockDevice.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Volume.html
- https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_VolumeAttachment.html
