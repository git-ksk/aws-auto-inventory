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
- Any contextual link in this milestone is confined to a single captured
  record/file or an explicitly validated same-account/scan-region/snapshot
  source match, with original reference visible; ambiguous, unknown-scope,
  duplicate or unobserved target means no link. Cross-file topology and
  cross-account joins are not required for 0.2.5 and are deferred unless
  separately scoped. An observed reference never proves existence.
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
   Chromium/WebKit. Check keyboard and no-JS paths, narrow scroll, no
   silent omissions, visible print scope and actual generated PDF sample.
   Compare the same tasks against 0.2.4, inspect real screens, and record
   failures instead of claiming usability from passing unit tests alone.
5. Use the one existing Downstream CI for all unit/compatibility/integration/
   archive/browser/performance regression. Retain old 1,000-file/20,000-
   record and structured-rich gates and the 250-volume capacity test.
   Add service-aware fixtures to the same suites; verify optional derived
   view rollback, deterministic budgets and no new outbound requests.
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
