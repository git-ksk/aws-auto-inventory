# Long-term exploration: Inventory-first IaC

Recorded 2026-12-12 JST. **Concept only; deferred, unscheduled and not approved for implementation.** This is not part of the HTML report roadmap, a release commitment, or authorization for AWS writes. The existing offline reporting scope, security gates and upstream-first maintenance policy remain unchanged. Revisit only after the current product is mature and a separate decision is made; prefer a separate project for an execution engine and its credentials.

## Motivation

Explore whether AWS Auto Inventory's captured JSON could seed a Terraform-like declarative workflow: existing AWS environment -> inventory JSON -> configuration reference and editable desired state -> plan -> explicitly authorized apply -> re-observation and verification. The observation is not itself a desired state or a safe API request. The aim is a coherent inventory-first workflow for existing environments rather than another generic IaC engine for its own sake.

## Candidate architecture (not an implementation design)

- Reuse upstream AWS Auto Inventory for capture; preserve immutable raw snapshots, provenance, observed account/region and collection coverage evidence. Continue generating offline design reports independently.
- Normalize supported observations into a separate, versioned desired-state JSON model. Adopt selected existing resources explicitly; distinguish observed, managed, unknown, absent, read-only, sensitive and write-only properties. Do not assume complete capture or infer intent. Stable logical identities, provider identifiers and dependency references must be separate.
- Plan: compare selected desired state with freshly verified actual state and the last managed state where relevant. Produce a deterministic, reviewable artifact showing no-op, create, update, replacement, delete, unsupported, unknown and blocked operations; identify ordering, affected scope and uncertainty. Offline plans against cached snapshots must be labeled provisional, not authorized live changes.
- Apply: a separate privileged execution boundary, consuming a specific approved plan rather than arbitrary observed JSON or arbitrary API calls. Revalidate target identity, plan integrity, expiry and freshness; stop on stale/ambiguous state. Default deny writes and deletion/replacement; require separate explicit authorization, least privilege, locking/concurrency controls, idempotency where supported, durable execution records, bounded retries, asynchronous operation tracking, dependency ordering, partial failure handling and re-observation. Do not promise universal rollback, atomicity, idempotency or drift detection.
- Drift: compare only explicitly managed and supported properties; missing/failed scan output is not proof of deletion. Avoid claiming equivalence when schemas omit unknown or write-only properties. Keep state and plans private, protect secret references, never commit real inventory, credentials or execution records.

Illustrative interface (not available): import captured snapshot; generate desired JSON; edit selected properties; plan; inspect and approve plan; apply; verify/drift. Neither arbitrary scan definitions nor discovered API names are a safe generic write allowlist.

## Alternatives and related work to assess first

- [AWS Cloud Control API](https://docs.aws.amazon.com/cloudcontrolapi/latest/userguide/what-is-cloudcontrolapi.html): common resource CRUD and CloudFormation resource schemas may reduce provider-specific execution code. Investigate coverage by resource and operation, identifiers, read-only/create-only/write-only properties, JSON Patch behavior, stabilization, permissions and costs. Do not assume the inventory response shape matches the Cloud Control model, or that all AWS services/operations are supported.
- [Terraform AWS Cloud Control provider](https://github.com/hashicorp/terraform-provider-awscc): evaluate reuse of an existing plan/state/apply engine rather than recreating it. Terraform supports JSON configuration syntax; JSON-based IaC alone is not novel.
- [Former2](https://github.com/iann0036/former2), [Terraformer](https://github.com/GoogleCloudPlatform/terraformer), [aws2tf](https://github.com/aws-samples/aws2tf) and [CloudFormation IaC Generator](https://docs.aws.amazon.com/AWSCloudFormation/latest/UserGuide/generate-IaC.html): related approaches to existing-resource discovery, import and definition generation. Recheck current maintenance, licenses, coverage and import semantics before adopting anything. The existence of a similar direct inventory-to-apply project has not been ruled out.
- Compare direct Cloud Control execution, generation/import into Terraform or OpenTofu (including JSON configuration), and CloudFormation integration. Prefer existing safe, maintained engines if they satisfy the goal. Avoid compulsory service-specific mappings where possible, but acknowledge that normalization, resource identities, dependencies and unsupported operations may need explicit adapters. Never silently drop unsupported resources.

## Deferred feasibility gates (not scheduled work)

1. Establish an actual use case beyond the existing report, compare existing tools and confirm a useful gap. Check upstream direction and project/licensing boundaries.
2. Offline proof with fictional snapshots for a very small supported resource set: schema normalization, explicit adoption, typed identity and deterministic read-only plan. Unknowns must block unsafe decisions; no network or AWS writes.
3. Evaluate real read-only discovery only with separately authorized scope, IAM and cost assessment. Prove safe change detection and stale-plan refusal before considering execution.
4. If still justified, separately authorize a disposable sandbox proof with narrowly scoped non-destructive operations, independent safety review, failure injection and verified cleanup. Production apply, deletion, replacement and broad service coverage are not assumed follow-ons.

## Non-goals now

No implementation, issue backlog, version assignment, execution CLI, write permissions, new dependency, AWS calls, state backend, automatic apply or change to the published renderer. Current milestones (CloudShell validation, report comparison, masking and stability) remain independent. This memo is a place to preserve an idea, not an instruction to agents to implement it.
