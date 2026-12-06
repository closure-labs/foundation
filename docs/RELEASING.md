# Releasing Foundation

Each release has a branch named for its full version, such as `release-0.8.4`, and a matching immutable tag, `v0.8.4`. Use the branch for preparation and review. Consumers that need a specific release use the published tag and lock its commit and Nix content hash. Consumers that follow development can still use `github:closure-labs/foundation/main`.

## 1. Cut a branch

Run **Cut release branch** from `main` in GitHub Actions. Enter the full version and the starting ref. Start from `main` for a normal release. Start from an earlier `release-X.Y.Z` branch or `vX.Y.Z` tag for a maintenance release. The workflow creates the new branch once. Subsequent edits go through pull requests against that branch. For an existing version tag, choose that tag as the starting ref to add a matching branch without changing its release.

For a routine Finite upgrade, the next release must contain the previously accepted Foundation commit. Merge any release-only changes back into `main` before cutting the next regular release, or cut from a branch that already contains them. Carrying the actual commit forward preserves ancestry for downstream verification.

If a maintenance base predates this process, bring the current release and CI workflows forward in the preparation PR. GitHub runs the tag-push workflow from the tagged revision.

## 2. Prepare and validate the branch

1. Update `VERSION` and `foundation.json.version` together in a PR against the new release branch.
2. Move the relevant `Unreleased` entries to a dated `## [X.Y.Z] - YYYY-MM-DD` changelog section. Keep an empty `Unreleased` section and update comparison links.
3. Review dependency changes, licenses and the setup instructions. Run:

```sh
nix develop --no-update-lock-file path:.#ci --command bash tests/ci.sh
bash tests/nix-check.sh
```

Merge through normal review and wait for **CI gate** on the resulting release branch commit. If the branch was cut at a commit that already contains all release metadata, the tag workflow supplies full exact-commit CI. Record any physical host and activation checks performed for the release.

## 3. Tag the reviewed branch tip

From a Git checkout of the reviewed release commit, verify its identity and metadata, then create an annotated tag:

```sh
python3 scripts/release.py --check &&
release_version=$(cat VERSION) &&
git fetch origin "refs/heads/release-$release_version" &&
test "$(git rev-parse HEAD)" = "$(git rev-parse FETCH_HEAD)" &&
git tag -a "v$release_version" -m "Foundation v$release_version" &&
git push origin "refs/tags/v$release_version"
```

Create a new version and branch for subsequent releases and leave published tags in place.

## 4. Review and publish the draft

The tag workflow checks that the tag identifies the matching branch tip, runs full CI for that commit, and prepares the GitHub release draft. Review the notes, download the source archive, and run `sha256sum -c SHA256SUMS` before publishing. Keep GitHub release immutability enabled so the published version can be verified downstream.

For a transient preparation failure, rerun the original **Prepare release** run triggered by pushing the tag while it still matches the reviewed branch tip. Finite and the Foundation home updater use that tag-push run as release evidence. If the tagged source needs a code change, review it through a new version and tag. A maintainer publishes the draft after review.

## 5. Adopt the version in Finite

Select a published version from Finite’s Foundation updater and approve the resulting Tack pin PR separately. The reviewed source identifies the version tag, the exact Git commit, the content hash and the successful release workflow. Publication leaves existing consumer profiles and pins in place until they apply an update. See [Migration](MIGRATION.md#move-an-older-consumer-onto-main) for personal consumers that follow `main`.

## Repository protections

Require reviewed pull requests and **CI gate** on `main` and `release-*`, with force pushes and deletion blocked. Keep the merge queue on `main`, and use required status checks and up-to-date PR branches for the wildcard release rules. Allow the **Cut release branch** workflow to create new version branches. Restrict creation of `v*` tags to release maintainers and block tag updates. Keep default Actions permissions read-only and grant release jobs write access for their own operations.
