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

## How affected checks are selected

The [generated manifest](../modules/ci/_graph.json) records feature ownership, private assets, schema-specific dependency edges, profile roots and build-check roots. `lib.ciGraph` exports the same value. The planner combines changed-file owners with dependency closures to select affected cases and checks.

A shorter plan requires:

- A successful GitHub Actions `CI gate` on the exact base commit.
- A supported graph that matches pure source regeneration.
- The same graph at the base commit.
- Known ownership for every runtime change.

Without that evidence, CI runs full validation. Rename detection is disabled so both old and new paths are considered. Missing files, unknown ownership, changed graphs and descriptor fingerprints force the conservative path. Documentation skips require the same proof; the generated architecture diagram is never documentation-only.

Manual runs, merge groups, release calls and explicit checkout overrides always validate fully. Focused runs request affected build checks plus generated-file checks. Nix's derivation cache determines what actually rebuilds.

Pull requests and merge groups use the configured Nix substituters and run the
same build and evaluation steps. The CI workflow skips Magic Nix Cache on
these temporary refs so its cache uploads do not delay the required `CI gate`.
Main branch builds still use Magic Nix Cache.

Focused changes to the shared Nixpkgs provider, home constructor or public
exports also run the Nix contract suite. Default profile matrices alone do not
exercise restrictive package policies, invalid constructor inputs or explicit
configuration roots; an unchanged dependency graph must not skip those cases.
Bluefin aspect changes also retain contracts, covering both stock CLI ownership
and explicitly selected personal packages for Bluefin and Bluefin DX.

## Automation dependency updates

Same-major GitHub Action pin updates use an `automation` plan when the exact base has a successful CI gate and the generated dependency graph is unchanged and valid. The planner compares the complete Git diff: only existing workflow `uses:` lines may change, preserving the action identity and changing only a full commit SHA and its version comment. Documentation may accompany those changes.

[Flake-owned plan declarations](../modules/ci/_plans.nix), exported as `lib.ciPlans`, name the selected checks. The generated manifest carries the same declarations, and the graph check verifies those names against the actual flake check outputs.

Automation plans run workflow lint, all fixtures and Python tests, plus the `profile-generation`, `check-tack-pins` and `ci-graph` build checks. They skip the profile matrix and full home build. This exercises Nix setup and packaged helpers while retaining the strict required gate. Major action updates, workflow logic/permissions/runner changes, added or deleted workflows, mixed runtime changes and unavailable diff evidence use full validation.

A dependency label alone never selects this shortcut. In particular, Tack lock changes can update Den, Home Manager and shared package sources, affecting every profile; those still run full validation. Manual, release and merge-group runs remain full even for action-pin-only changes.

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
The configured Decider App opens a separate PR at that exact commit. Review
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

## Scheduled Tack updates

`lock-update.yml` checks every four hours (23 minutes past the hour, UTC), and
supports manual dispatch. It refreshes Tack pins and synchronizes `gen`
with Den's tested revision. Unchanged pins skip validation and PR creation.
Changed pins pass the existing fixture and Nix checks before opening or updating
one PR on `automation/flake-lock`. The Decider App token allows normal PR CI to
run. The separate weekly stable Home Manager release workflow is unchanged.

Configure `DECIDER_CLIENT` as a repository variable, `DECIDER_KEY` as a secret,
and `DECIDER_BOT_LOGIN` as the exact installed App bot login (for example,
`ci-decider[bot]`; Maestro uses `cl-decider[bot]`). Install that App on Foundation
with Contents and Pull requests write access. There is no personal-token fallback.
Enable squash merging and Allow auto-merge in repository settings.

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
