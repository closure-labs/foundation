# Releasing Foundation

Each major and minor series has a maintenance branch. For example, `release-0.5` carries `v0.5.1`, `v0.5.2`, and later patches in that series. A new major or minor version starts its own line, such as `release-0.6` or `release-1.0`. Consumers lock an exact commit and Nix content hash. Finite follows its configured maintenance branch by default. Other consumers can select a full published tag or follow `github:closure-labs/foundation/main`.

## 1. Start a release line

To start a new major or minor series, open a PR against `main` that updates `VERSION` and `foundation.json.version` and prepares the corresponding dated changelog section. After the resulting `main` push passes **CI gate**, automation compares the versions before and after that push and creates `release-X.Y` once at the exact commit that passed. Branch creation prepares the line for release review.

For bootstrap or deliberate lineage selection, run **Cut release line** from `main` in GitHub Actions. Enter the series, such as `0.5`, or a full version, such as `0.5.1`. Choose `main`, another `release-X.Y` branch, or a published `vX.Y.Z` tag as the starting point. Use the existing tag when creating a line at a historical release. Once the line exists, advance it through reviewed pull requests.

If a maintenance base predates this process, bring the current release and CI workflows forward in the preparation PR. GitHub runs the tag-push workflow from the tagged revision.

## 2. Prepare and validate a version

For a patch, use a PR against the existing `release-X.Y` branch. Backport the changes needed for the patch. Dependabot's GitHub Actions updates and automatic Tack proposals target `main`. Carry needed dependency updates to the release line in a reviewed backport.

To [reuse full checks from main](CI.md#reuse-full-checks-for-maintenance-backports), wait for the successful `main` push before opening a matching backport. A separate version bump or any other change to build inputs requires fresh validation.

1. Update `VERSION` and `foundation.json.version` together for the patch.
2. Move the relevant `Unreleased` entries to a dated `## [X.Y.Z] - YYYY-MM-DD` changelog section. Keep an empty `Unreleased` section and update comparison links.
3. Review dependency changes, licenses and setup instructions. Run the release checks.

```sh
nix develop --no-update-lock-file path:.#ci --command bash tests/ci.sh
bash tests/nix-check.sh
```

Merge through normal review and wait for **CI gate** on the resulting series commit. CI checks that the version stays in the target branch's series. When a line was cut directly at the reviewed main commit with complete metadata, the tag workflow supplies full exact-commit CI. Record any physical host and activation checks performed for the release.

The next version Finite adopts must contain the Foundation commit it currently accepts. If Finite adopted a release-only commit that a subsequent series needs to carry forward, merge the actual commit into `main` before cutting that line. Backporting the same file changes does not carry the commit ancestry required by the updater.

## 3. Preview and tag the reviewed branch tip

Run **Preview release** from `main` in GitHub Actions with the full version, such as `0.6.0`. It verifies the exact maintenance branch tip, its metadata, and an empty `Unreleased` section. It also confirms that the most recent exact push CI passed and the version tag is available. Review the extracted notes and use the annotated-tag commands in the run summary. Those commands fetch the maintenance branch again and check that the previewed commit is still its tip.

For a new line with no release-branch push, the preview can use successful push CI for the same commit on `main`'s first-parent history. The preview reads repository state and produces a summary. The annotated tag push starts **Prepare release**.

Keep published tags in place as the series branch advances.

## 4. Review and publish the draft

The tag workflow checks that the tag identifies a commit on the first-parent history of its release line, runs full CI for that exact commit, and prepares a GitHub release draft with **Latest** off. Review the notes and source archive, and run `sha256sum -c SHA256SUMS` before publishing. Keep GitHub release immutability enabled so the published version can be verified downstream.

For a transient failure, rerun the original **Prepare release** run triggered by the tag push. It can validate the same immutable commit after the branch advances. Finite and the Foundation home updater use that original tag-push run and its **Release validation / CI gate** as release evidence. If review finds that the tagged source needs a code change, prepare a new version and tag.

A maintainer publishes the reviewed draft. Publish an older maintenance line with **Latest** off. For example, run `gh release edit v0.5.2 --draft=false --latest=false`. To designate the current release, select **Set as latest release** when publishing, or pass `--latest` to `gh release edit` alongside `--draft=false`.

## 5. Adopt the version in Finite

Finite's scheduled updater evaluates the exact tip of its configured maintenance
branch, currently `release-0.6`. It requires **CI gate** to pass in the latest
attempt of Foundation's canonical push run for that branch and revision. A newer
qualified tip can be proposed before it has a tag. To adopt a specific published
version, run Finite's updater with that exact tag and wait for the tag-push
validation. The resulting Tack pin PR records the commit, the Nix content hash,
and the matching CI attempt. Review that PR separately.
[Finite's Foundation delivery policy](https://github.com/closure-labs/finite/blob/main/docs/foundation-delivery.md)

To switch Finite to a new series, update its `sources/foundation-release-line`
in a reviewed Finite PR. Review forward ancestry before cutting the next line
as described above. Personal profiles keep their existing lock until their
owner updates it. [Migrate a personal configuration to main](MIGRATION.md#move-an-older-consumer-onto-main)

## Repository protections

Before cutting the first line, a repository administrator must import the [release branch ruleset](../.github/rulesets/release-lines.json) into GitHub. It requires reviewed pull requests, **CI gate**, and up-to-date PR branches on `release-*` and blocks force pushes and deletion. The cut workflow verifies the active rules before creating a line. Keep the merge queue on `main`.

Import the [version tag ruleset](../.github/rulesets/release-tags.json) to block moves and deletions of `v*` tags. Restrict tag creation to release maintainers. Keep default Actions permissions read-only and grant release jobs write access for their own operations.
