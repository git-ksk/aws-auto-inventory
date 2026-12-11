# Upstream maintenance

The recorded upstream commit is in UPSTREAM_SHA. The scheduled Upstream watch workflow checks the public upstream main weekly (Monday 01:17 UTC) and on demand. It is read-only: no bot token, branch writes, PR creation, AWS calls or release permissions. An update causes a nonzero exit and a visible failed check; inspect its log. Fork scheduled workflows may need activation after merge.

From the fork's clean, current local main, with configured origin/upstream remotes and an authenticated gh CLI:

    python3 downstream/tools/sync_upstream.py
    python3 downstream/tools/sync_upstream.py --propose

The second command explicitly authorizes a draft sync PR. It refuses stale local main, unexpected remotes, history divergence, existing branches, policy/workflow changes, conflicts and failed diff checks. It builds in a disposable detached worktree, records the new upstream SHA and updates the renderer baseline if present. It does not execute newly fetched upstream source on the authenticated host; required read-only PR CI and review form the execution and acceptance boundary. It never merges the PR, force-pushes, runs AWS, or releases. If a push succeeds but PR creation fails, inspect the resulting remote branch manually. Review upstream changes, dependency alerts, full regression, compatibility and changelog before merging. Changes touching repository policy or workflows require a manually prepared sync PR.

Fully unattended PR creation is intentionally not enabled: the repository CI remains read-only and cannot create PRs. A maintainer or separately authorized trusted local scheduler can invoke --propose without granting write access to CI. Do not use pull_request_target or store a publishing token for this purpose.
