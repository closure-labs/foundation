import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch


spec = importlib.util.spec_from_file_location("release", Path(__file__).resolve().parents[1] / "scripts/release.py")
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseMetadataTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        (self.root / "VERSION").write_text("0.1.0\n")
        (self.root / "foundation.json").write_text(json.dumps({"schema": 1, "compatibility": 1, "version": "0.1.0"}))
        self.changelog = """# Changelog

## [Unreleased]

- Future work that must not leak into release notes.

## [0.1.0] - 2026-10-16

### Added

- The first release.

## [0.0.1] - 2026-10-01

- Older work that must not leak into release notes.

[0.1.0]: https://example.com/releases/v0.1.0
"""
        self.write_changelog(self.changelog)

    def write_changelog(self, contents):
        (self.root / "CHANGELOG.md").write_text(contents)

    def test_extracts_only_matching_version(self):
        self.assertEqual(release.release_metadata(self.root, "v0.1.0"), ("0.1.0", "### Added\n\n- The first release.\n"))

    def test_initial_release_omits_trailing_links(self):
        self.write_changelog(self.changelog.split("## [0.0.1]")[0] + "[0.1.0]: https://example.com\n")
        self.assertEqual(release.release_metadata(self.root)[1], "### Added\n\n- The first release.\n")

    def test_rejects_wrong_tags(self):
        for tag in ("v0.2.0", "0.1.0", "v0.1.0-rc.1", "v0.1.0;echo injected"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                release.release_metadata(self.root, tag)

    def test_release_branch_matches_version_series(self):
        self.assertEqual(release.release_metadata(self.root, branch="release-0.1")[0], "0.1.0")
        for branch in ("release-0.2", "release-0.1.0", "release-00.1"):
            with self.subTest(branch=branch), self.assertRaisesRegex(ValueError, "belongs to release-0.1"):
                release.release_metadata(self.root, branch=branch)

    def test_rejects_invalid_versions(self):
        for version in ("", "v0.1.0", "0.1", "00.1.0", "0.1.0\n0.2.0"):
            (self.root / "VERSION").write_text(version)
            with self.subTest(version=version), self.assertRaises(ValueError):
                release.release_metadata(self.root)

    def test_rejects_mismatched_foundation_version(self):
        (self.root / "foundation.json").write_text(json.dumps({"schema": 1, "version": "0.0.1"}))
        with self.assertRaisesRegex(ValueError, "version must match VERSION"):
            release.release_metadata(self.root, "v0.1.0")

    def test_rejects_invalid_foundation_metadata(self):
        for metadata in ({"schema": 2, "version": "0.1.0"}, {"schema": 1}, [], None):
            with self.subTest(metadata=metadata):
                (self.root / "foundation.json").write_text(json.dumps(metadata))
                with self.assertRaisesRegex(ValueError, "foundation.json"):
                    release.release_metadata(self.root)

    def test_rejects_missing_foundation_metadata(self):
        (self.root / "foundation.json").unlink()
        with self.assertRaises(FileNotFoundError):
            release.release_metadata(self.root)

    def test_rejects_malformed_foundation_metadata(self):
        (self.root / "foundation.json").write_text("{")
        with self.assertRaises(json.JSONDecodeError):
            release.release_metadata(self.root)

    def test_rejects_missing_duplicate_undated_and_empty_sections(self):
        variants = (
            self.changelog.replace("[0.1.0]", "[0.2.0]"),
            self.changelog + "\n## [0.1.0] - 2026-10-16\n\n- Duplicate.\n",
            self.changelog.replace(" - 2026-10-16", " - Unreleased"),
            self.changelog.replace("2026-10-16", "2026-02-30"),
            self.changelog.replace("- The first release.", ""),
        )
        for contents in variants:
            self.write_changelog(contents)
            with self.subTest(contents=contents), self.assertRaises(ValueError):
                release.release_metadata(self.root)


class ReleaseBranchTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.git("init", "-q", "--initial-branch=main")
        self.published = self.commit("0.8.3")
        self.git("tag", "-am", "Release 0.8.3", "v0.8.3")
        self.remote("release-0.8", self.published)
        self.main = self.commit("0.9.0")
        self.remote("main", self.main)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Release test", "-c", "user.email=release@example.test", *args],
                                       cwd=self.root, text=True).strip()

    def commit(self, version=None):
        if version is not None:
            (self.root / "VERSION").write_text(version + "\n")
            self.git("add", "VERSION")
        self.git("commit", "--allow-empty", "-qm", "Release fixture")
        return self.git("rev-parse", "HEAD")

    def remote(self, branch, sha):
        self.git("update-ref", f"refs/remotes/origin/{branch}", sha)

    def test_resolves_main_release_branches_and_annotated_tags(self):
        for version in ("0.9", "0.9.0"):
            for base, sha in (("main", self.main), ("release-0.8", self.published), ("v0.8.3", self.published)):
                with self.subTest(version=version, base=base):
                    self.assertEqual(release.release_branch_source(self.root, version, base), ("release-0.9", sha))
        self.assertEqual(release.release_branch_source(self.root, "0.8", "v0.8.3"), ("release-0.8", self.published))

    def test_existing_version_can_only_be_backfilled_at_its_tag(self):
        self.assertEqual(release.release_branch_source(self.root, "0.8.3", "v0.8.3"), ("release-0.8", self.published))
        with self.assertRaisesRegex(ValueError, "already exists"):
            release.release_branch_source(self.root, "0.8.3", "main")

    def test_rejects_unknown_or_invalid_references(self):
        for version, base in (("01.8.4", "main"), ("0.08", "main"), ("v0.9", "main"),
                              ("0.9", "../main"), ("0.9", "release-0.7"), ("0.9", "release-0.8.3")):
            with self.subTest(version=version, base=base), self.assertRaises(ValueError):
                release.release_branch_source(self.root, version, base)

    def test_repeated_creation_accepts_same_commit_and_never_moves_a_branch(self):
        policy = json.dumps(json.loads((Path(__file__).resolve().parents[1] / ".github/rulesets/release-lines.json").read_text())["rules"])
        for current in (self.main, self.published):
            with self.subTest(current=current), patch.dict("os.environ", {"GITHUB_REPOSITORY": "closure-labs/foundation"}), \
                    patch.object(release, "release_branch_source", return_value=("release-0.9", self.main)), \
                    patch.object(release.subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], 0, policy, ""),
                        subprocess.CompletedProcess([], 1, "", "already exists"),
                        subprocess.CompletedProcess([], 0, current + "\n", ""),
                    ]) as command:
                if current == self.main:
                    self.assertEqual(release.cut_release_branch(self.root, "0.9", "main"), f"release-0.9 points to {self.main}")
                else:
                    with self.assertRaisesRegex(ValueError, "update it through a pull request"):
                        release.cut_release_branch(self.root, "0.9", "main")
                self.assertEqual(command.call_count, 3)
                self.assertTrue(command.call_args_list[0].args[0][-1].endswith("/rules/branches/release-0.9"))
                create = command.call_args_list[1].args[0]
                self.assertIn("POST", create)
                self.assertIn("ref=refs/heads/release-0.9", create)
                self.assertNotIn("PATCH", command.call_args_list[2].args[0])

    def test_cut_rejects_an_unprotected_branch_before_creating_it(self):
        with patch.dict("os.environ", {"GITHUB_REPOSITORY": "closure-labs/foundation"}), \
                patch.object(release.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "[]", "")) as command:
            with self.assertRaisesRegex(ValueError, "Install the release-line ruleset"):
                release.create_release_branch("release-0.9", self.main)
            self.assertEqual(command.call_count, 1)
            self.assertTrue(command.call_args.args[0][-1].endswith("/rules/branches/release-0.9"))

    def test_main_minor_bump_can_be_processed_after_main_advances(self):
        patch_commit = self.commit("0.9.1")
        unchanged = self.commit()
        self.remote("main", unchanged)
        self.assertEqual(release.bumped_release_line(self.root, self.main, self.published), ("release-0.9", self.main))
        self.assertIsNone(release.bumped_release_line(self.root, patch_commit, self.main))
        self.assertIsNone(release.bumped_release_line(self.root, unchanged, patch_commit))

    def test_batched_main_push_cuts_at_the_validated_head(self):
        head = self.commit()
        self.remote("main", head)
        self.assertEqual(release.bumped_release_line(self.root, head, self.published), ("release-0.9", head))
        with self.assertRaisesRegex(ValueError, "must precede"):
            release.bumped_release_line(self.root, self.main, head)

    def test_main_major_bump_is_detected_at_the_merge_commit(self):
        self.git("switch", "-qc", "major-bump")
        side_commit = self.commit("1.0.0")
        self.git("switch", "-q", "main")
        self.git("merge", "--no-ff", "-qm", "Merge major bump", "major-bump")
        merged = self.git("rev-parse", "HEAD")
        self.remote("main", merged)
        self.assertEqual(release.bumped_release_line(self.root, merged, self.main), ("release-1.0", merged))
        with self.assertRaises(ValueError):
            release.bumped_release_line(self.root, side_commit, self.main)
        with self.assertRaisesRegex(ValueError, "must precede"):
            release.bumped_release_line(self.root, merged, side_commit)

    def test_automatic_cut_rejects_commit_outside_main(self):
        unmerged = self.commit("0.10.0")
        with self.assertRaises(ValueError):
            release.bumped_release_line(self.root, unmerged, self.main)

    def test_automatic_cut_creates_only_the_new_line_and_does_not_rewind_it(self):
        patch_commit = self.commit("0.9.1")
        self.remote("main", patch_commit)
        with patch.object(release, "create_release_branch", return_value="created") as create:
            self.assertEqual(release.cut_after_ci(self.root, self.main, self.published), "created")
            create.assert_called_once_with("release-0.9", self.main)
            create.reset_mock()
            self.remote("release-0.9", patch_commit)
            self.assertIn("already contains", release.cut_after_ci(self.root, self.main, self.published))
            self.assertIn("No new release line", release.cut_after_ci(self.root, patch_commit, self.main))
            create.assert_not_called()

    def test_release_tag_resolves_after_series_moves_with_both_event_sha_forms(self):
        self.git("switch", "-qc", "maintenance", self.published)
        patch_commit = self.commit("0.8.4")
        self.remote("release-0.8", patch_commit)
        self.git("tag", "v0.8.4")
        annotated = self.git("rev-parse", "refs/tags/v0.8.3")
        self.assertNotEqual(annotated, self.published)
        for expected in (None, self.published, annotated):
            with self.subTest(expected=expected):
                self.assertEqual(release.resolve_release_tag(self.root, "v0.8.3", expected), self.published)
        self.assertEqual(release.resolve_release_tag(self.root, "v0.8.4", patch_commit), patch_commit)

    def test_release_tag_rejects_wrong_series_and_wrong_event_commit(self):
        self.remote("release-0.9", self.main)
        self.git("tag", "v0.8.4", self.main)
        self.git("tag", "v0.8.3-rc.1", self.published)
        for tag, expected in (("v0.8.4", None), ("v0.8.3", self.main), ("v0.8.3-rc.1", None), ("v0.8", None)):
            with self.subTest(tag=tag, expected=expected), self.assertRaises(ValueError):
                release.resolve_release_tag(self.root, tag, expected)

    def test_release_tag_rejects_a_merged_side_parent(self):
        self.git("switch", "-qc", "patch", self.published)
        side_commit = self.commit("0.8.4")
        self.git("tag", "v0.8.4", side_commit)
        self.git("switch", "-qc", "maintenance", self.published)
        self.git("merge", "--no-ff", "-qm", "Merge maintenance patch", "patch")
        self.remote("release-0.8", self.git("rev-parse", "HEAD"))
        with self.assertRaises(ValueError):
            release.resolve_release_tag(self.root, "v0.8.4", side_commit)


if __name__ == "__main__":
    unittest.main()
