# Continuous integration

CI validates configurations without activating a home. The always-running **CI gate** is the required merge check.

## Run checks locally

```sh
# Fixtures, workflow lint and release metadata
nix develop --no-update-lock-file path:.#ci --command bash tests/ci.sh

# Full profile matrix and build checks
bash tests/nix-check.sh
```

Use `bash tests/nix-check.sh --no-build` for evaluation only. Matrix batches are capped at two profiles; add `--batch-size 1` to evaluate one at a time.

Full runs cover contracts, every [declared profile case](../modules/ci/profiles/_cases.json)
and all [flake-owned full-plan checks](../modules/ci/_plans.nix). These include
the home, password-manager, consumer-template, profile-generation, graphical
wrapper/icon and generated-file checks. The generated graph validates this
catalog against the actual flake outputs; do not maintain a separate manual count.

## Retiring upstream workarounds

The [organization registry](https://github.com/closure-labs/.github/blob/main/registry.toml)
tracks the upstream signals. A read-only worker runs
`python3 .github/upstream/prepare.py ID` in a disposable checkout. It needs
Nix, Python, and the GitHub CLI with read access. A successful run can leave
a checked diff for a draft PR. An unchanged tree means the fix is not yet
eligible or is already applied. Review errors before retrying.

| ID | Required evidence before merging |
| --- | --- |
| `foundation-activation` | Home Manager PR 10320 is in the Tack pin. The merged activation script works with modern and older Nix profiles and legacy nix-env. |
| `foundation-chromium` | arboard PR 261 has merged. Check both launcher modes and password managers. Before merging, verify the pinned 1Password includes the fix, restart Chromium in native GNOME Wayland, paste a harmless title and check cursor size. |
| `foundation-yq` | The stable binary contains x/net v0.65.0 or later without a replacement. The desktop closure, packaged CLI, profile generation and generated graph pass. |
| `foundation-ffmpeg` | The weekly FFmpeg tag contains both security fixes and the desktop closure passes. Keep the public desktop input pointing at the shared weekly channel and remove only the redundant snapshot. |

Keep `chromium-wayland.yml` as the only Chromium proposal writer for the
seven-day shadow period. Compare its decisions with the organization report,
check any existing Decider proposal, then run
`python3 watch/cutover.py ../foundation` from the organization repository.
Review the diff that removes the old schedule and preserves manual dispatch
before enabling the replacement writer. Keep the ordinary lock update and release
workflows in place. Run `python3 -B tests/test_upstream_retirement.py` to
exercise the offline fixtures, including failed-build rollback.

## How affected checks are selected

The [generated manifest](../modules/ci/_graph.json) records feature ownership, private assets, schema-specific dependency edges, profile roots and build-check roots. `lib.ciGraph` exports the same value. The planner combines changed-file owners with dependency closures to select affected cases and checks.

A shorter plan requires:

- A successful GitHub Actions `CI gate` on the exact base commit.
- A supported graph that matches pure source regeneration.
- The same graph at the base commit.
- Known ownership for every runtime change.

Without that evidence, CI runs full validation. Rename detection is disabled so both old and new paths are considered. Missing files, unknown ownership, changed graphs and descriptor fingerprints force the conservative path. Documentation skips require the same proof; the generated architecture diagram is never documentation-only.

Manual runs, merge groups, release calls, version-branch pushes and explicit checkout overrides always validate fully. Focused runs request affected build checks plus generated-file checks. Nix's derivation cache determines what actually rebuilds.

Focused changes to the shared Nixpkgs provider, home constructor or public
exports also run the Nix contract suite. Default profile matrices alone do not
exercise restrictive package policies, invalid constructor inputs or explicit
configuration roots; an unchanged dependency graph must retain those cases.
Bluefin aspect changes also retain contracts, covering both stock CLI ownership
and explicitly selected personal packages for Bluefin and Bluefin DX.

## Reuse merge-queue checks on main

Before installing Nix, an ordinary push to `main` checks the newest canonical
merge-queue run for the exact checkout commit. Its current attempt must have
run and passed the fixtures, full Nix checks and gate in this repository. The
push can then record a full plan and skip the repeated fixture suite and Nix
job. It still checks release metadata, retains the push boundary for release
creation and publishes its own required `CI gate`.

The workflow summary links to the reused run and attempt. The gate verifies
the same evidence again. If the attempt changes or the evidence disappears,
the gate fails. Use **Re-run all jobs** to check for fresh evidence. If the
initial lookup cannot verify a match, CI installs Nix, runs the fixtures and
uses the normal affected-check rules above. PR and merge-queue validation,
manual runs, release calls and explicit checkout overrides remain unchanged.

## Reuse full checks for maintenance backports

Let the `main` push finish before opening a backport to `release-X.Y`. A
same-repository PR checks its proposed merge commit. The branch push checks
the actual merged commit again. Both can skip the fixture suite and Nix build
when full validation already passed on `main`.

CI looks for the exact commit on the first-parent history of `main`. For a
cherry-pick, it takes the newest matching tree among the last 100 first parents.
Every file, directory and mode must match. Only the contents of a regular
`CHANGELOG.md` may differ. The release checkout must pass its own version,
branch and changelog checks. It retains its own source hash and artifacts.

The latest canonical `main` push attempt must have passed its gate with full
validation. If that push reused the merge queue, CI also verifies the
fixtures, Nix checks and gate on that exact queue commit. Focused checks alone cannot qualify
a backport. Missing evidence or different inputs use normal CI. The workflow
summary links to the runs it reused. The release gate rechecks that evidence
and fails if it changed.

The updater still waits for a successful `CI gate` on the exact release push.
GitHub runner scheduling can add a short delay. Manual runs, explicit checkout
overrides, merge groups and release validation calls retain their full checks.

## Binary cache

CI uses Nix's usual substituters by default. To reuse signed builds across
fresh runners, create a public Cachix cache with a managed signing key. Review
the contents and redistribution rights of the selected closures before enabling
public uploads.

1. Set the repository variable `FOUNDATION_CACHIX_SCOPE` to `pilot` **first**.
   The pilot publishes the compiled Xinux GUI and the patched yq used by
   the CI shell, including their runtime dependencies. It leaves the
   revision-specific Foundation launcher and home profiles out of publication.
2. Restrict the `foundation-cache` environment to `main` and add
   `CACHIX_AUTH_TOKEN` there as an environment secret with write access
   to this cache only.
3. Set `FOUNDATION_CACHIX_CACHE` to the cache name and
   `FOUNDATION_CACHIX_PUBLIC_KEY` to its public signing key as repository
   variables. PR, merge-queue and delivery-branch validation use only the public
   settings. The CI plan and gate are unchanged.

**Publish Foundation binary cache** runs outside the gate on the exact
revision of a successful `main` push. In pilot mode it checks signed metadata
for each output before building. A missing or unverifiable entry goes through
normal Nix realization. If both outputs are signed already, it skips the upload.
The first publication can require a separate build. A PR that changes one of
these derivations must still build it until a trusted push publishes the result.

To check reuse, compare the publisher's two store paths in its job summary with
the next full CI run on a fresh runner. Look for `copying path` from your
Cachix URL for `yq-go` in fixtures and the compiled `xinux-software-center` in
the Nix job. A wrapper with the same name and a different hash may still build.
Compare elapsed fixture and Nix job times across equivalent full runs and
include the publisher's time and Cachix storage and transfer costs.

Setting the scope to `full` or leaving it unset preserves the existing three
roots for configured publishers. These are the default workstation, the
`role-cache` home with all catalog roles, and the wrapped Xinux Software
Center. No home is activated. Desktop clients can use the same substituter
and public key through their trusted Nix daemon configuration. Remove the
cache name and public key to disable the integration. Removing only the scope
selects full publication.

## Automation checks

Same-major GitHub Action pin updates use an `automation` plan when the exact base has a successful CI gate and the generated dependency graph is unchanged and valid. The planner compares the complete Git diff: only existing workflow `uses:` lines may change, preserving the action identity and changing only a full commit SHA and its version comment. Documentation may accompany those changes.

Each [check declaration](../modules/ci/_checks.nix) holds its feature roots and its Nix builder. The flake projects the names into `lib.ciPlans` and the roots into the generated manifest. Planning reads the manifest without evaluating builders. The graph check verifies that all public Nix checks are registered.

Automation plans run workflow lint, all fixtures and Python tests, plus the `profile-generation`, `check-tack-pins` and `ci-graph` build checks. They skip the profile matrix and full home build. This exercises Nix setup and packaged helpers while retaining the strict required gate. Major action updates, workflow logic/permissions/runner changes, added or deleted workflows, mixed runtime changes and unavailable diff evidence use full validation.

A dependency label alone never selects this shortcut. In particular, Tack lock changes can update Den, Home Manager and shared package sources, affecting every profile; those still run full validation. Manual, release and merge-group runs remain full even for action-pin-only changes.

A PR to `main` that only edits existing [Nix contract scripts](../scripts/ci_plan.py)
also runs the automation checks **plus every Nix contract**. This keeps the
policy, profile and source provenance assertions while avoiding unrelated
matrix evaluations and builds. The same green base and unchanged graph are
required. Each job verifies the entire merge diff against the first parent.
Changing file modes, adding or moving scripts, or mixing in any other file
requires full validation. The merge queue still runs the full suite.

## Keep generated files current

```sh
nix run path:.#write-ci-graph
```

The command writes the manifest and [diagram](ARCHITECTURE.md). Drift fails CI. The gate recomputes the plan and rejects missing results, changed selections, failures, cancellations or an unexpected skipped Nix job.

See [module conventions](MODULES.md) before changing dependency declarations. Record validation results in the pull request rather than adding temporary reports to the documentation tree.

## Review and merge

`main` requires a GitHub approval and the GitHub Actions `CI gate`. GitHub
records `/decider approve <sha>` as a comment in Foundation. Ask an eligible
reviewer to approve a maintainer-authored PR through GitHub's **Approve** action.

When the maintainer is the only available reviewer, dispatch **Open Decider
review handoff** from `main` with their original PR number and full head SHA.
The configured Decider App opens a separate PR at that exact commit against
the same `main` or `release-X.Y` base. Review
and approve the App-authored PR in GitHub, then close the original once the
handoff is verified. The workflow leaves approval and merging to humans.

A rerun at the same commit returns the existing open handoff. For a new
revision, close the previous handoff and delete its `decider/pr-<number>`
branch before dispatching again.

Repository administrators enable the merge queue on `main` through an active
branch ruleset. Keep independent approval, stale-approval dismissal and the
GitHub Actions `CI gate` required. With the queue active, clear **Require
branches to be up to date before merging** so approved commits can enter the
queue as `main` moves. GitHub runs full validation on the combined commit
through `merge_group`. Allow enough queue time for the full CI run. Use
**Merge when ready** after approval to let GitHub queue the PR.

In the active `main` ruleset, **Build concurrency** controls how many merge
queue entries can start checks at once. CI for different PRs and merge-group
refs runs independently as hosted runners become available. A new commit to
the same PR supersedes its earlier CI run. [GitHub merge queue settings](https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue#managing-a-merge-queue)

## Tack input proposals

Tack owns the Nix inputs. Dependabot updates GitHub Actions only; do not
enable its Nix updater or a Renovate Nix manager here. Both primarily
manage native flake locks, and Foundation's root lock has no inputs.

**Propose Tack input updates** (`lock-update.yml`) has three lanes:

| Lane | Trigger | PR |
| --- | --- | --- |
| Rolling | Daily at 16:23 UTC, or manual | Refreshes moving pins and pairs Den with its tested gen revision. Reuses `automation/flake-lock`, preserves approved or queued proposals, and enables approval-gated auto-merge. |
| Stable | Mondays at 08:41 UTC, or manual | Advances Nixpkgs, Home Manager, and Stylix together once their release branches and the FlakeHub mirrors are available. Reuses `automation/stable-home-release` for review and manual queueing. |
| Exact | Manual: select devenv or import-tree and enter a full upstream commit SHA | Updates the fixed pin via Tack without changing its source repository. Reuses `automation/tack-<pin>`; queue manually after review. |

Review [Tack tool upgrades](MODULES.md#upgrade-tack) as vendor changes. The
tool revision and vendored resolver are verified together before publication.

The resolver uses the workflow's read-only GitHub token for Tack lookups.
When its two pin files change, it checks that the declarations match the lock.
A separate runner verifies those same files from the current attempt before
minting the Decider App token. It rechecks review and queue state before
refreshing a rolling proposal. The App-authored PR and its merge group run
full validation. If publication fails or `main` moves during resolution, use
a fresh dispatch or **Re-run all jobs** to resolve again.

Configure `DECIDER_CLIENT` as a repository variable, `DECIDER_KEY` as a secret,
and `DECIDER_BOT_LOGIN` as the exact installed App bot login (for example,
`ci-decider[bot]`; Maestro uses `cl-decider[bot]`). Install that App on Foundation
with Contents and Pull requests write access. There is no personal-token fallback.
Keep Allow auto-merge enabled. The repository's merge queue controls the merge method.

An active main branch ruleset must require at least one approving review,
dismiss stale approvals on new commits, and require `CI gate` from GitHub Actions
(integration ID 15368). Do not give the Decider App a ruleset bypass. Keep Dale
eligible to approve independently of the App. The merge helper verifies these
review/check requirements, the PR author, source repository, branch, and file
allowlist before enabling GitHub auto-merge against the observed head SHA.
Missing settings fail closed, leaving the PR open for manual attention. Classic
branch protection alone is insufficient for this helper; use an active ruleset.
Approval plus passing required checks permits GitHub to merge; a subsequent pin
refresh requires fresh approval. Scheduled execution can be delayed by GitHub.

## Stable Nami proposals

**Propose stable Nami updates** runs daily at 07:17 UTC. To check sooner,
dispatch [nami-update.yml](../.github/workflows/nami-update.yml) from `main`.
The resolver verifies the upstream stable release for x86_64 Linux and
compares it with the pin on `release-0.7`. If a newer release is available,
a fresh runner applies only its version and archive hash. Publication uses
the same repository-scoped Decider App as the Tack proposals.

Review the PR from `automation/nami-release-0.7` against `release-0.7`.
The workflow leaves an open proposal alone, including while it awaits
approval. If either branch moves during resolution, start a fresh run.
Merging the pin after approval and CI updates Foundation's CLI package.
Finite picks up the matching daemon when it builds and publishes a signed
host kit with that Foundation revision.
