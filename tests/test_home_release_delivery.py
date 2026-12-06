"""Published release pins stay distinct from main and qualify exact tag pushes."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_home import INFO, LOCK, ROOT, home


class HomeReleaseDelivery(unittest.TestCase):
    tag = "v0.2.0"
    next_tag = "v0.3.0"

    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "home-manager"

    def test_template_and_status_hold_the_exact_tag_without_checking_main(self):
        info = {**INFO, "releaseTag": self.tag}
        home.make_template(ROOT, info, self.root, LOCK)
        self.assertIn(f"/{self.tag}", (self.root / "flake.nix").read_text())
        node = home.foundation_node(self.root)
        self.assertEqual(node["original"], home.foundation_reference(self.tag))
        self.assertEqual(node["locked"]["rev"], INFO["rev"])
        self.assertEqual(node["locked"]["narHash"], INFO["narHash"])
        before = home.tree_digest(self.root)
        status = io.StringIO()
        with (
            patch.object(home, "github_api") as api,
            patch.object(home, "main_data") as main,
            contextlib.redirect_stdout(status),
        ):
            home.status(self.root, machine=True)
            self.assertEqual(json.loads(status.getvalue())["release_tag"], self.tag)
            self.assertFalse(json.loads(status.getvalue())["update_available"])
            home.update(self.root)
        api.assert_not_called()
        main.assert_not_called()
        self.assertEqual(home.tree_digest(self.root), before)

    def test_explicit_release_retains_tag_and_revalidates_across_release_branches(self):
        home.make_template(ROOT, {**INFO, "releaseTag": self.tag}, self.root, LOCK)
        candidate = {**INFO, "rev": "b" * 40, "version": "0.3.0", "releaseTag": self.next_tag}
        old_digest = home.tree_digest(self.root)

        def resolve(command):
            self.assertEqual(command[:3], ["nix", "flake", "lock"])
            stage = Path(command[-1].removeprefix("path:"))
            self.assertIn(f"/{self.next_tag}", (stage / "flake.nix").read_text())
            home.write_json(stage / "flake.lock", home.consumer_lock(LOCK, candidate, self.next_tag))

        with patch.object(home, "release_data", return_value=(candidate, LOCK)) as release, \
             patch.object(home, "github_api", return_value={"status": "diverged"}) as compare, \
             patch.object(home, "run", side_effect=resolve), patch.object(home, "build", return_value="activation"), \
             patch.object(home, "prepare_generation"), patch.object(home, "revalidate_candidate") as revalidate, \
             patch.object(home, "commit_stage") as commit:
            home.update(self.root, selected_release=self.next_tag)
        release.assert_called_once_with(self.next_tag)
        compare.assert_not_called()
        commit.assert_called_once()
        self.assertEqual(revalidate.call_count, 2)
        self.assertEqual(home.tree_digest(self.root), old_digest)

    def test_explicit_tag_on_the_same_commit_records_a_pin_without_history_lookup(self):
        home.make_template(ROOT, INFO, self.root, LOCK)
        candidate = {**INFO, "releaseTag": self.tag}
        with patch.object(home, "release_data", return_value=(candidate, LOCK)), patch.object(home, "github_api") as api:
            self.assertEqual(home.available(self.root, selected_release=self.tag), (INFO, candidate, LOCK))
        api.assert_not_called()

    def test_release_selection_rejects_a_mutable_release_and_peels_an_annotated_tag(self):
        release = {
            "tag_name": self.tag, "id": 5, "draft": False, "prerelease": False, "immutable": True,
            "published_at": "2026-01-01T00:00:00Z",
            "html_url": f"https://github.com/{home.REPOSITORY}/releases/tag/{self.tag}",
        }
        ref = {"ref": f"refs/tags/{self.tag}", "object": {"type": "tag", "sha": "b" * 40}}
        annotated = {"tag": self.tag, "sha": "b" * 40, "object": {"type": "commit", "sha": INFO["rev"]}}
        with patch.object(home, "github_api", return_value={**release, "immutable": False}) as api:
            with self.assertRaisesRegex(ValueError, "immutable stable release"):
                home.release_selection(self.tag)
        api.assert_called_once()
        with patch.object(home, "github_api", side_effect=[release, ref, annotated]):
            self.assertEqual(home.release_selection(self.tag), (INFO["rev"], {"id": 5, "url": release["html_url"]}))

    def test_release_ci_requires_the_tag_push_and_its_current_gate(self):
        workflow = {"id": 1, "path": home.RELEASE_WORKFLOW, "state": "active"}
        run = {
            "id": 2, "run_number": 3, "workflow_id": 1, "run_attempt": 1,
            "path": home.RELEASE_WORKFLOW, "head_sha": INFO["rev"], "head_branch": self.tag,
            "event": "push", "repository": {"full_name": home.REPOSITORY},
            "head_repository": {"full_name": home.REPOSITORY}, "status": "completed", "conclusion": "success",
        }
        runs = {"total_count": 1, "workflow_runs": [run]}
        gate = {"name": "Release validation / CI gate", "head_sha": INFO["rev"],
                "status": "completed", "conclusion": "success"}
        jobs = {"total_count": 1, "jobs": [gate]}
        with patch.object(home, "github_api", side_effect=[workflow, runs, run, jobs, run]) as api:
            self.assertEqual(home.require_ci(INFO["rev"], self.tag)["workflow"], home.RELEASE_WORKFLOW)
            self.assertIn(f"branch={self.tag}&event=push", api.call_args_list[1].args[0])
        with patch.object(home, "github_api", side_effect=[workflow, runs, {**run, "event": "workflow_dispatch"}]):
            with self.assertRaisesRegex(ValueError, "canonical push"):
                home.require_ci(INFO["rev"], self.tag)
        with patch.object(home, "github_api", side_effect=[workflow, runs, run, jobs, {**run, "run_attempt": 2}]):
            with self.assertRaisesRegex(ValueError, "changed while checking jobs"):
                home.require_ci(INFO["rev"], self.tag)

    def test_old_release_helper_cannot_silently_remove_a_tag_pin(self):
        with (
            patch.object(home, "release_selection", return_value=(INFO["rev"], {"id": 5})),
            patch.object(home, "require_ci", return_value={"runId": 6}),
            patch.object(home, "immutable_data", return_value=(INFO, LOCK)),
        ):
            with self.assertRaisesRegex(ValueError, "predates release-aware home updates"):
                home.release_data(self.tag)

    def test_explicit_release_rejects_version_downgrades(self):
        home.make_template(ROOT, {**INFO, "releaseTag": self.tag}, self.root, LOCK)
        candidate = {**INFO, "version": "0.1.0", "rev": "b" * 40, "releaseTag": "v0.1.0"}
        with patch.object(home, "release_data", return_value=(candidate, LOCK)):
            with self.assertRaisesRegex(ValueError, "would downgrade"):
                home.available(self.root, selected_release="v0.1.0")
