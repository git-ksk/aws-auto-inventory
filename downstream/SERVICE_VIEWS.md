# 0.2.5 — Service-aware configuration sheets

## Decision and product objective

The 0.2.4 generic renderer is the permanent complete fallback, not a prototype
to discard. Improve the ability to identify resources, understand their
settings, and inspect the underlying evidence without learning raw JSON
structure. Service-aware views are optional, bounded projections of captured
data. This milestone does not implement environment comparison, effective
network reachability, automatic diagrams, or an AWS scanner.

The primary test is whether a reader can find a resource and its relevant
settings in a realistic synthetic document, not how many JSON keys have
friendly labels. In the default eligible view, display meaningful resource
headings, grouped parameters and compact tables for genuinely tabular
settings. Avoid displaying the same generic tree again above or below an
equivalent service-aware sheet by default. Keep explicit access to the
complete generic view and canonical JSON; distinguish an overview from a
complete parameter sheet.

## First implementation scope (six API operations)

| Domain / operation | Reader-oriented sections | Important nested table |
| --- | --- | --- |
| VPC / ec2:describe_vpcs | Identity, CIDR, DNS-related observed fields, tenancy, tags | Observed CIDR associations |
| VPC / ec2:describe_subnets | Identity, VPC, AZ, CIDR, IP assignment, observed counts, tags | Observed IPv6 associations |
| VPC / ec2:describe_route_tables | Identity, VPC, associations, routing, tags | Routes and associations |
| EC2 / ec2:describe_instances | Identity, observed state/type, image, network, security, storage, IAM/metadata options, tags | Interfaces, security groups, block-device mappings |
| EC2 / ec2:describe_volumes | Identity, type/size/IOPS/throughput, encryption, placement, attachment, tags | Attachments |
| VPC / ec2:describe_security_groups | Identity, VPC, description, ingress, egress, tags | Rules with protocol, ports and peer evidence |

Lists above are display concepts, not a mandatory collection checklist.
Only show observed fields; absent DNS attributes, settings, associations,
attachments, etc. are not assumed. Do not invoke separate APIs to fill them.
A descriptive heading for a missing section is unnecessary. Use exact
documented capture paths; unsupported shape/size falls back without loss.

## Reusable presentation contract

- Keep source parsing, typed Number lexemes, exact tuple paths, file provenance,
  source ordering, safety and distribution boundaries from 0.2.4.
- Add declarative service presentation profiles to the existing operation
  registry: bilingual section headings, explicitly ordered path selectors,
  list columns, and nested row specifications. Resolve with common helpers
  over RecordPlan/ObservedRecord/parameter_nodes, not ad hoc per-service
  HTML or JS. Do not require a profile to render a new API or key.
- Shape adapters validate the exact captured response before projection.
  The pinned scan.py supports a full response dict (removes ResponseMetadata),
  a result_key selection, and jq projections. The default ec2 sample has no
  result_key for these six operations. Verify the envelope keys Vpcs,
  Subnets, RouteTables, Reservations/Instances, Volumes, SecurityGroups
  and the corresponding explicitly selected arrays. Preserve envelope
  siblings, reservation siblings and empty containers. An arbitrary
  projection with the same API filename is not necessarily a resource list.
  Require shape and identifier evidence appropriate to the profile; if
  ambiguous, unexpected or malformed, keep generic rendering. Never change
  scanner code, call AWS or assume completeness from an operation filename.
- Resolve each selector against exact paths. Assign each observed leaf
  (including empty objects/arrays and null) to a section at most once.
  Retain unassigned settings in a visible "Other observed settings" section
  with exact original keys/values; preserve structural and wrapper evidence.
  Use a generic fallback if a complete service-aware sheet cannot be made.
  Section reordering is presentational; canonical source order never changes.
  For this milestone ownership selectors are exact top-level record keys;
  a nested table may select exact relative key paths inside the owned subtree.
  This avoids ambiguous overlapping ownership and keeps the general
  extension point small. A new path grammar requires a separate review.
- A Name tag may be displayed only if a single unambiguous observed string
  is present; duplicate, conflicting, empty or malformed tags must not
  determine identity. Keep identifiers and every original tag available.
  Duplicate resource IDs remain separate observed records with source paths.
- Preserve original protocol, port, destination and target data. Security
  group rules keep direction and original peer type (IPv4, IPv6, referenced
  group, prefix list), each peer description, and all additional fields.
  Do not silently flatten multiple peers into a lossy row or infer port
  ranges for ICMP/all-protocol/missing fields. Route rows preserve all
  observed destination/target variants, state and origin, including
  unknown and conflicting fields. Do not infer effective route precedence,
  public/private subnet classification, attachment health, or connectivity.
- Contextual links in this milestone are confined to a single captured
  record/file and exact source paths. Cross-file links, topology and
  cross-account joins are deferred. An observed reference never proves existence.
- Keep separate overview vs complete detail, semantic search regions,
  full-file copy, explicit global filter vs local record search, stable
  anchors, keyboard access and no-JS access. Print complete selected
  settings and residuals, not just the current screen row/page or overview.
  Reuse existing compact complete-matrix print for suitable shapes.
- No new runtime dependency, workflow, remote asset or credential. Charge
  every derived view against the existing per-file and aggregate budgets,
  including search/print/alternative views. Do not duplicate whole records
  or retain parsed snapshots in memory. On budget failure preserve the
  complete prior generic/raw fallback and explicit scope; never truncate.
  Keep prior capacity and all fixed performance thresholds.

## Implementation invariants (design review refinements)

### Model and profile contract

- Separate capture-shape adaptation, presentation planning, and rendering.
  A profile is immutable, keyed by the exact service/operation, with a stable
  section ID, language-independent path selectors, ordered columns, and
  bilingual labels. No executable callbacks, dynamic expressions, external
  configuration loading, HTML/CSS/JS fragments or plugins in profiles. Keep
  the standalone Python file and one shared renderer.
- Extend RecordPlan with exact observed record paths (including envelope
  prefixes) and explicit residual source nodes. Do not reconstruct paths from
  a displayed ID or assume the last integer is globally unique. Classify
  root arrays and envelope arrays by explicitly allowed paths and nonempty
  string identifiers in each record. Empty arrays are observed empty data,
  not a verified absence of resources. Partial, projected, inconsistent or
  mixed-shape records are not silently dropped: use the complete generic
  renderer for that input file. An identifier is evidence of a captured
  field, not proof of resource identity or authenticity. The scanner can
  store projections/overwrite results under one API filename and may expose
  pagination tokens; the report cannot recover omitted results or certify
  completeness.
- Validate profile definitions before use: unique stable IDs, supported path
  grammar, no duplicate or prefix-overlapping *ownership* selectors, valid
  column selectors and nonempty labels in both languages. Overview columns
  may reference the same settings, but complete detail assigns every leaf
  path exactly once. Use exact keys and typed array indices, never dotted
  strings or suffix matching. Unknown future keys remain visible in the
  residual section, including keys inside a recognized nested object or row.
  Preserve original array indices, container boundaries and empty values.
- Build a transient plan of references to original values, not converted
  copies. Reconcile its complete-detail coverage against the canonical
  traversal (path, value type and exact numeric lexeme) before accepting
  the projection. Preserve wrapper/envelope sibling nodes, including
  continuation tokens, separately with their exact paths. A plan mismatch,
  unsupported selector shape or ambiguous association must select the
  complete fallback, not an incomplete dedicated view.

### Nested-table and semantics contract

- A row represents one observed array element at its exact source path.
  Nested peers can be shown as child rows or grouped detail; never create
  a Cartesian product or imply that two independently observed arrays align.
  Keep all additional fields in the row's residual detail. A column can
  show an explicit not-present marker for a missing key, but this is not
  a value, zero, false, null, or evidence of an AWS default. For a malformed
  or over-complex row, use complete grouped detail rather than lossy flattening.
- Keep the raw literal alongside any friendly label for protocol codes,
  enumeration values, ports and target fields. Do not interpret an omitted
  port as all ports, a blackhole route as proof of reachability, a group
  reference as an attached group, or a tag as a unique resource identifier.
  Units only for explicitly defined source fields; never convert numbers
  through floating point or silently substitute units. No derived health,
  compliance or public/private classifications.
- The six operations share a VPC/compute visual vocabulary, but retain the
  exact EC2 API and source region in headings and technical information.
  A VPC section can show observed subnet/VPC/route-table identifiers, not
  invent a VPC-to-subnet inventory. For this milestone cross-file links and
  resource joins are explicitly excluded. Search/filter by observed IDs is
  the navigation path. Grouping by domain must not change file identity,
  scan scope, account isolation or completeness counts.

### Fallback, capacity, and view consistency

- Stage optional service-aware markup transactionally under the unchanged
  source, node, per-file byte and aggregate budgets. Reserve enough
  capacity for the complete 0.2.4 view first; no greedy enhanced view may
  force a later otherwise-eligible file into raw-only output. The implementation
  must first determine the 0.2.4 allocation in input order, then permit
  enhancements only within remaining headroom after reserving that allocation
  (or a conservative per-file non-increasing replacement). A full-envelope
  candidate that was raw-only in 0.2.4 may use only unreserved headroom.
  Do not retain multiple full rendered reports to implement reservation.
  If necessary
  use a bounded common plan/renderer and shared presentation, rather than
  storing two whole details or separate search copies. Preserve exact
  canonical output and existing compact/raw capacity. Rollback all partial
  derived markup, counters and navigation state on limit/eligibility
  failure; test both early and late failures and later eligible files.
- The fallback ladder is service-aware (when complete and affordable),
  existing complete generic structured view, existing on-demand/raw view,
  and existing report-wide compact fallback. Clearly label selected view
  and fallback reason without representing it as an input error. The complete generic alternative may use the existing bounded on-demand
  tree over the same canonical JSON rather than a duplicate static tree.
  Service sheets and raw JSON remain complete without JS; the generic tree
  is an optional JS interaction. Retain an existing complete compact matrix
  rather than replace it with a less dense or incomplete alternative. No partial
  profile application that silently excludes records.
- Search and copy have stable data contracts independent of styling.
  Global search includes canonical JSON/provenance and visible localized
  labels; record search includes only observed record terms, not print
  provenance or other records. Switching views preserves filter scope;
  full-file copy always uses canonical source JSON. Print never silently
  reduces to an overview, current record or page. A complete matrix may
  replace individual sheets only if all data including envelope/residual
  siblings remains printed (or separately printed in full). Ensure no-JS
  access to complete source and complete readable settings.
- Do not raise existing ceilings to accommodate the feature. Reuse the
  current CI and fixture builders; define service-aware benchmarks before
  implementation within existing absolute limits, and compare capacity,
  generated bytes and responsiveness against 0.2.4 on identical inputs.
  Keep mixed-profile and unknown-file cases, including the existing
  250-volume case and aggregate budget boundary, in permanent regression.
  See browser/PERFORMANCE.md for the predeclared mixed-service workload.

## AWS meaning and terminology gate

Reviewed against official AWS API references on 2026-12-12 JST.
A presentation label must describe the exact API, record-relative field path,
direction and object scope; a matching leaf name alone is not semantic evidence.
Preserve every original key/literal, including unknown enum values and
simultaneously observed variants. Do not turn a configuration observation into
an assertion about effective network reachability, authorization, health,
compliance or completeness. Missing, null, false, zero and empty remain distinct.

| Operation | Required semantics and prohibited inference |
| --- | --- |
| describe_security_groups | Inbound peer fields are Source / 通信元; outbound peer fields are Destination / 通信先. Preserve IPv4, IPv6, referenced group/account and prefix list, per-peer descriptions and residuals. TCP/UDP FromPort/ToPort are range bounds; ICMP/ICMPv6 are type/code. IpProtocol -1 means all protocols. Preserve numeric/unknown protocol and omitted values, never invent range or effective permission. |
| describe_route_tables | Group observed destination variants separately from target variants, route State and creation Origin. Include known target variants such as egress-only IGW, NAT instance, carrier/local gateways, core network ARN, next-hop IP and ODB network ARN; unknown fields remain residual. Multiple variants are shown together, not picked or paired by guess. blackhole is an unavailable target observation; active is not end-to-end reachability. Main is the main-route-table association flag, not a public-subnet flag. |
| describe_vpcs | CidrBlock is primary IPv4 CIDR; preserve additional IPv4/IPv6 associations and association state. IsDefault and InstanceTenancy have their own meanings. DNS support/hostnames normally require DescribeVpcAttribute; show only explicitly captured values, not assumed defaults. |
| describe_subnets | AvailableIpAddressCount counts available IPv4 addresses. MapPublicIpOnLaunch is automatic public IPv4 allocation at launch; AssignIpv6AddressOnCreation concerns IPv6 allocation on interface creation. Neither proves public reachability. Ipv6Native is IPv6-only; do not infer missing CIDRs or classify public/private from flags. |
| describe_instances | Distinguish instance, interface, volume and metadata change states. IamInstanceProfile is not proof of effective permissions. HttpTokens and HttpEndpoint are observed IMDS configuration; pending is not applied. Block-device DeleteOnTermination deletes a volume; ENI Attachment.DeleteOnTermination deletes an interface at instance termination, not at stop. Do not confuse either with instance termination protection. Device names are observed EC2 mappings, not guest filesystem mount points. |
| describe_volumes | Size in GiB; Throughput in MiB/s; Iops in operations/s, retaining the captured value rather than measured performance. Encrypted is volume encryption; not proof of backup, access control or all data protection. MultiAttachEnabled is configuration, not a count of attached instances. Attachment State and volume State are distinct. |

The reusable ColumnGroup assigns multiple explicit, non-overlapping paths to a
column without merging rows or discarding alternate values. Bilingual notes
are static presentation metadata. Semantic field annotations use an exact
operation and relative path (typed array-index slots), never global units
based on the final key. Preserve complete generic and raw fallback; legacy
generic labels remain neutral rather than acquiring guessed units.

Official references (consulted for this review):
- Security group rules: https://docs.aws.amazon.com/vpc/latest/userguide/security-group-rules.html
- IpPermission: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_IpPermission.html
- Route and association: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Route.html ; https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_RouteTableAssociation.html
- VPC and separate attributes: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Vpc.html ; https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeVpcAttribute.html
- Subnet: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Subnet.html
- EC2 and metadata: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_DescribeInstances.html ; https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_InstanceMetadataOptionsResponse.html ; https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_EbsInstanceBlockDevice.html
- EBS: https://docs.aws.amazon.com/AWSEC2/latest/APIReference/API_Volume.html

Before any later profile is implemented, record its API/field-path contract
and add a bilingual semantic regression in the existing CI. Initial review
of later profiles (not implementation scope of 0.2.5):

| API | Guardrail |
| --- | --- |
| RDS describe_db_instances | AllocatedStorage GiB, BackupRetentionPeriod days, MultiAZ configuration distinct from read replicas or tested failover; PubliclyAccessible does not prove reachability. https://docs.aws.amazon.com/AmazonRDS/latest/APIReference/API_DBInstance.html |
| S3 list_buckets | Bucket listing only; separate observations required for encryption, versioning, policy and public access. Collection region is not proof of bucket location. https://docs.aws.amazon.com/AmazonS3/latest/userguide/list-buckets.html ; https://docs.aws.amazon.com/AmazonS3/latest/API/API_GetBucketEncryption.html |
| IAM list_roles | AssumeRolePolicyDocument is a trust policy, not the role's effective permissions. Do not infer granted actions or successful assumption. https://docs.aws.amazon.com/IAM/latest/APIReference/API_UpdateAssumeRolePolicy.html |
| Lambda list_functions | MemorySize MB, Timeout seconds; function settings do not prove invocation success or effective permissions. https://docs.aws.amazon.com/lambda/latest/api/API_FunctionConfiguration.html |

Independent-review refinements: neutral unknown keys even if they share
a known key's spelling; all semantic annotations keyed by exact API/path.
A missing group means no recognized selected field, not absence of all
future variants. Search indexes actual fields/values and intended labels,
not missing markers or row ordinals. Reuse the same nested-table DOM in
responsive row layouts; keep ordinary short rules together in print.
Retain legacy capacity and complete matrix/JSON behavior.

Regression requirements: inbound/outbound headings never interchanged,
TCP/UDP and ICMP/ICMPv6 mixed with all/unknown protocols and absent fields;
conflicting route variants, unknown targets, association flags; scoped EBS
units (same-named unknown nested field must not inherit units), subnet IPv4
count/assignment, VPC DNS absence, distinct EC2 deletion/IMDS state meanings.
Check actual emitted bilingual HTML and print, not only definitions; repeat
visual acceptance after column grouping or responsive changes.

## Acceptance (freeze before implementation)

1. Verify shape adapters with synthetic full envelopes, selected arrays,
   nested reservations, empty/partial data, malformed and projected forms,
   wrapper siblings and unknown fields. For supported shapes compare exact
   paths, leaf values, types and lexical numbers to captured JSON; for
   unsupported shapes verify generic fallback and raw fidelity.
2. Contract tests for definitions (valid paths, no duplicate assignment,
   deterministic ordering, nonconflicting fields, bilingual headings) and
   a synthetic new operation using the shared helpers without new HTML/JS
   logic. Nested tables must preserve every peer/route field, missing/null/
   false/empty, duplicate IDs and source paths. Hostile keys/values must be
   escaped in all views. Verify complete print/copy and generic access.
3. Extend the deterministic public demo with full-envelope and selected
   array examples, meaningful route and SG rules (including IPv6, prefix
   list and group peers), EC2 interfaces/attachments, unknown settings,
   multi-account and multi-region examples, and an explicit limitation
   example. Synthetic only; preserve the eight-file Pages allowlist.
4. User-task acceptance: from contents, locate VPC CIDR and its observed
   subnet/route references; find EC2 type, IP, associated SG ID and disk
   mapping; find SG ingress/egress and all peer types; find EBS encryption,
   size and attachment; locate an unknown setting and its raw source.
   Verify these tasks in English/Japanese at desktop/mobile widths on
   Chromium/WebKit. Require all task answers to be directly traceable to
   the captured fixture and reachable through the primary navigation and
   named sections without opening raw JSON (except the explicit raw-source
   task). Record the steps, any extra clicks, and actual screen evidence
   for the same input on 0.2.4 and the candidate. No claim of improvement
   solely from additional headings or translated labels. Check keyboard,
   no-JS paths, narrow scroll, no silent omissions, visible print scope and
   actual generated PDF sample. Record failures rather than claiming
   usability from passing unit tests alone.
5. Use the one existing Downstream CI for all unit/compatibility/integration/
   archive/browser/performance regression. Retain old 1,000-file/20,000-
   record and structured-rich gates and the 250-volume capacity test.
   Add service-aware fixtures to the same suites; verify optional derived
   view rollback, deterministic budgets and no new outbound requests.
   Include full envelopes with additional siblings and continuation tokens,
   mixed supported/unsupported inputs, incomplete nested rows, missing
   versus explicit null/false/empty, hostile tags/keys, and budget rollback
   that does not starve later generic files. Compare actual printed cells
   and residuals against canonical values, not only page counts.
   Document measured evidence; no relaxed gate or skipped regression.
6. Complete scoped review and obtain explicit merge/release approval before
   publication of the version or fictional demo. No claim of live AWS,
   CloudShell or physical-printer certification.

## After 0.2.5

0.3.0 remains the explicit environment/subtree comparison milestone; integrate
the accepted renderer and keep comparison identity and missingness contracts.
Subsequent service profiles (RDS, S3, IAM, Lambda, ELB, gateways and ENIs)
are independently prioritized using actual readability and source coverage.
Add them through the same profiles, adapters and regression suites, rather
than requiring separate renderers or workflows. Plan further patch releases
as warranted; no commitment to implement every AWS API. Cross-file topology,
sharing/masking and collection remain separately scoped.
