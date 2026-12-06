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
        self.git("init", "-q")
        self.git("commit", "--allow-empty", "-qm", "Published release")
        self.published = self.git("rev-parse", "HEAD")
        self.git("tag", "-am", "Release 0.8.3", "v0.8.3")
        self.git("update-ref", "refs/remotes/origin/release-0.8.3", self.published)
        self.git("commit", "--allow-empty", "-qm", "Development")
        self.main = self.git("rev-parse", "HEAD")
        self.git("update-ref", "refs/remotes/origin/main", self.main)

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=Release test", "-c", "user.email=release@example.test", *args],
                                       cwd=self.root, text=True).strip()

    def test_resolves_main_release_branches_and_annotated_tags(self):
        self.assertEqual(release.release_branch_source(self.root, "0.8.4", "main"), ("release-0.8.4", self.main))
        for base in ("release-0.8.3", "v0.8.3"):
            with self.subTest(base=base):
                self.assertEqual(release.release_branch_source(self.root, "0.8.4", base), ("release-0.8.4", self.published))

    def test_existing_version_can_only_be_backfilled_at_its_tag(self):
        self.assertEqual(release.release_branch_source(self.root, "0.8.3", "v0.8.3"), ("release-0.8.3", self.published))
        with self.assertRaisesRegex(ValueError, "already exists"):
            release.release_branch_source(self.root, "0.8.3", "main")

    def test_rejects_unknown_or_invalid_references(self):
        for version, base in (("01.8.4", "main"), ("0.8", "main"), ("0.8.4", "../main"), ("0.8.4", "release-0.8.2")):
            with self.subTest(version=version, base=base), self.assertRaises(ValueError):
                release.release_branch_source(self.root, version, base)

    def test_repeated_creation_accepts_same_commit_and_never_moves_a_branch(self):
        for current in (self.main, self.published):
            with self.subTest(current=current), patch.dict("os.environ", {"GITHUB_REPOSITORY": "closure-labs/foundation"}), \
                    patch.object(release, "release_branch_source", return_value=("release-0.8.4", self.main)), \
                    patch.object(release.subprocess, "run", side_effect=[
                        subprocess.CompletedProcess([], 1, "", "already exists"),
                        subprocess.CompletedProcess([], 0, current + "\n", ""),
                    ]) as command:
                if current == self.main:
                    self.assertEqual(release.cut_release_branch(self.root, "0.8.4", "main"), f"release-0.8.4 points to {self.main}")
                else:
                    with self.assertRaisesRegex(ValueError, "update it through a pull request"):
                        release.cut_release_branch(self.root, "0.8.4", "main")
                self.assertEqual(command.call_count, 2)
                self.assertIn("POST", command.call_args_list[0].args[0])
                self.assertNotIn("PATCH", command.call_args_list[1].args[0])


if __name__ == "__main__":
    unittest.main()
