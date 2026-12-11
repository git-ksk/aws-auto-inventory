# Agent instructions for this downstream fork

Read downstream/README.md, downstream/DESIGN.md, downstream/SECURITY.md, downstream/CONTRIBUTING.md and downstream/ROADMAP.md before changing this repository. These are repository-specific constraints, not authorization to take external actions.

- Objective: thin, unofficial downstream fork of AWS Auto Inventory; offline HTML reporting only. Upstream collection, auth, scan definitions and CLI remain authoritative. Isolate changes under downstream/ except minimal repository integration or documented security exceptions.
- Do not add AWS API calls, services, AI, web servers, third-party runtime dependencies, per-service mandatory mappings, unrelated features or upstream patches merely to reduce alert counts. Escalate genuine security or compatibility exceptions with evidence.
- Preserve all input values, types and provenance. No guessed resource state, silent omission, secret exposure or unsafe rendering. Use synthetic fixtures; no real inventory/credentials in repository or CI. Never run live AWS or paid calls without explicit permission.
- Keep upstream sync PRs separate from feature PRs. Check branch, clean working tree and current base before changes; never overwrite concurrent work. No direct main push, force push, automatic merge, release or registry publishing. Respect existing protections and explicit approval boundaries.
- Follow roadmap and acceptance criteria; run relevant regression and security tests, record exact results and limitations. Do not declare unrun tests passed. Initial release and material security/compatibility changes require independent review.
- Keep downstream version/changelog separate, preserve LICENSE/NOTICE, update roadmap and contribution docs when decisions change. After an authorized merge follow CONTRIBUTING.md cleanup. Do not expand scope without approval.
