"""Published release pins stay distinct from main and qualify exact tag pushes."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_home import INFO, LOCK, ROOT, home


class ReleaseBranchDelivery(unittest.TestCase):
    branch = "release-0.6"

    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory) / "home-manager"
        self.installed = {**INFO, "version": "0.6.0", "upstreamBranch": self.branch}
        self.candidate = {**self.installed, "rev": "b" * 40, "upstreamCI": {"runId": 5, "runAttempt": 1}}
        self.ahead = {"status": "ahead", "merge_base_commit": {"sha": INFO["rev"]}}
        home.make_template(ROOT, self.installed, self.root, LOCK)
        self.main = self.enterContext(patch.object(home, "main_data", side_effect=AssertionError("checked main")))

    def legacy_template(self):
        # The original Finite receipt included upstreamBranch but both flake
        # declarations pointed at main, with the correct release commit locked.
        (self.root / "flake.nix").write_text(home.consumer_flake(INFO))
        home.write_json(self.root / "flake.lock", home.consumer_lock(LOCK, INFO))

    def test_template_tracks_the_release_line_and_holds_the_exact_revision(self):
        node = home.foundation_node(self.root)
        self.assertIn(f"/{self.branch}\"", (self.root / "flake.nix").read_text())
        self.assertEqual(node["original"], home.foundation_reference(self.branch))
        for field in ("rev", "narHash", "lastModified"):
            self.assertEqual(node["locked"][field], self.installed[field])
        for changes in ({"upstreamBranch": "main"}, {"upstreamBranch": "release-0.7"},
                        {"upstreamBranch": "release-00.6"}, {"upstreamBranch": None},
                        {"releaseTag": "v0.6.0"}, {"upstreamRelease": {}}):
            with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, "release branch"):
                home.make_template(ROOT, {**self.installed, **changes}, self.root, LOCK)

    def test_legacy_preview_status_and_notification_select_the_same_release_branch(self):
        self.legacy_template()
        before = home.tree_digest(self.root)
        output = io.StringIO()
        with (
            patch.object(home, "branch_data", return_value=(self.candidate, LOCK)) as resolve,
            patch.object(home, "github_api", return_value=self.ahead) as compare,
            patch.object(home, "capture", return_value="") as notify,
            patch.object(home, "build") as build,
            patch.dict(os.environ, XDG_STATE_HOME=str(self.root.parent / "state")),
            contextlib.redirect_stdout(output),
        ):
            home.update(self.root, check=True)
            self.assertIn(self.branch, output.getvalue())
            output.seek(0)
            output.truncate()
            home.status(self.root, machine=True, notify=True)
        status = json.loads(output.getvalue())
        self.assertTrue(status["update_available"])
        self.assertEqual(status["upstream_branch"], self.branch)
        self.assertIn(self.branch, notify.call_args.args[0][-1])
        self.assertEqual([call.args for call in resolve.call_args_list], [(self.branch,), (self.branch,)])
        compare.assert_called_with(f"compare/{INFO['rev']}...{self.candidate['rev']}")
        build.assert_not_called()
        self.assertEqual(home.tree_digest(self.root), before)

    def test_staged_update_preserves_or_repairs_release_branch_and_rechecks_ci(self):
        for legacy in (False, True):
            if legacy:
                self.legacy_template()
            before = home.tree_digest(self.root)

            def resolve(command):
                stage = Path(command[-1].removeprefix("path:"))
                self.assertIn(self.candidate["rev"], (stage / "flake.nix").read_text())
                home.write_json(stage / "flake.lock", home.consumer_lock(LOCK, self.candidate, self.candidate["rev"]))

            def build(stage, *, update_foundation):
                self.assertTrue(update_foundation)
                self.assertIn(f"/{self.branch}\"", (stage / "flake.nix").read_text())
                self.assertEqual(home.read_json(stage / "foundation.json"), self.candidate)
                self.assertEqual(home.foundation_node(stage)["original"], home.foundation_reference(self.branch))
                return "activation"

            with (
                self.subTest(legacy=legacy),
                patch.object(home, "branch_data", return_value=(self.candidate, LOCK)) as source,
                patch.object(home, "github_api", return_value=self.ahead),
                patch.object(home, "require_ci", return_value=self.candidate["upstreamCI"]) as ci,
                patch.object(home, "run", side_effect=resolve), patch.object(home, "build", side_effect=build),
                patch.object(home, "prepare_generation"), patch.object(home, "commit_stage") as commit,
            ):
                home.update(self.root)
            source.assert_called_once_with(self.branch)
            self.assertEqual(ci.call_count, 2)
            for call in ci.call_args_list:
                self.assertEqual((call.args, call.kwargs), ((self.candidate["rev"],), {"branch": self.branch}))
            commit.assert_called_once()
            self.assertEqual(home.tree_digest(self.root), before)

    def test_release_branch_lock_survives_stale_receipt_and_rejects_a_different_series(self):
        home.write_json(self.root / "flake.lock", home.consumer_lock(LOCK, self.candidate, self.branch))
        metadata = {"schema": 1, "compatibility": 1, "version": "0.6.1"}
        with patch.object(home, "capture", return_value=json.dumps(metadata)):
            self.assertEqual(home.installed_info(self.root)["upstreamBranch"], self.branch)
        with patch.object(home, "capture", return_value=json.dumps({**metadata, "version": "0.7.0"})):
            with self.assertRaisesRegex(ValueError, "release branch"):
                home.available(self.root)

    def test_legacy_declaration_repair_at_same_revision_and_explicit_version_opt_in(self):
        with patch.object(home, "branch_data", return_value=(self.installed, LOCK)):
            self.assertIsNone(home.available(self.root)[1])
            self.legacy_template()
            self.assertEqual(home.available(self.root)[1], self.installed)
        tag = "v0.6.0"
        candidate = {**INFO, "version": "0.6.0", "releaseTag": tag}
        with patch.object(home, "release_data", return_value=(candidate, LOCK)) as release:
            self.assertEqual(home.available(self.root, tag)[1], candidate)
        release.assert_called_once_with(tag)

    def test_branch_source_requires_matching_version_line_and_qualified_forward_history(self):
        resolved = {**home.foundation_reference(self.branch), **self.candidate}
        selected = {**self.candidate, "lock": LOCK, "metadata": {
            "schema": 1, "compatibility": 1, "version": "0.7.0"}}
        with (
            patch.object(home, "tack_source", return_value=resolved) as tack,
            patch.object(home, "capture", return_value=json.dumps(selected)) as capture,
            patch.object(home, "require_ci", return_value=self.candidate["upstreamCI"]) as ci,
        ):
            with self.assertRaisesRegex(ValueError, "release branch"):
                home.available(self.root)
        tack.assert_called_once_with(self.branch)
        self.assertIn("/" + self.candidate["rev"], capture.call_args.args[0][-1])
        ci.assert_called_once_with(self.candidate["rev"], branch=self.branch)
        with patch.object(home, "branch_data", return_value=(self.candidate, LOCK)):
            for wrong in ({"status": "diverged"}, {"status": "ahead", "merge_base_commit": {"sha": "c" * 40}}):
                with self.subTest(wrong=wrong), patch.object(home, "github_api", return_value=wrong):
                    with self.assertRaisesRegex(ValueError, "release-0.6 is not a forward update"):
                        home.available(self.root)

    def test_migration_follows_the_image_receipt(self):
        with patch.dict(os.environ, FINITE_FOUNDATION_METADATA=str(self.root / "foundation.json")), \
             patch.object(home, "branch_data", return_value=(self.candidate, LOCK)) as resolve:
            self.assertEqual(home.migration_data(), (self.candidate, LOCK))
        resolve.assert_called_once_with(self.branch)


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
            self.assertIn(candidate["rev"], (stage / "flake.nix").read_text())
            home.write_json(stage / "flake.lock", home.consumer_lock(LOCK, candidate, candidate["rev"]))

        def build(stage, *, update_foundation):
            self.assertIn(f"/{self.next_tag}", (stage / "flake.nix").read_text())
            self.assertEqual(home.locked_release_tag(stage), self.next_tag)
            return "activation"

        with patch.object(home, "release_data", return_value=(candidate, LOCK)) as release, \
             patch.object(home, "github_api", return_value={"status": "diverged"}) as compare, \
             patch.object(home, "run", side_effect=resolve), patch.object(home, "build", side_effect=build), \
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
            patch.object(home, "tack_source", return_value=INFO),
            patch.object(home, "require_ci", return_value={"runId": 6}),
            patch.object(home, "immutable_data", return_value=(INFO, LOCK)),
        ):
            with self.assertRaisesRegex(ValueError, "predates release-aware home updates"):
                home.release_data(self.tag)

    def test_release_pin_must_match_the_published_tag(self):
        with (
            patch.object(home, "release_selection", return_value=(INFO["rev"], {"id": 5})),
            patch.object(home, "tack_source", return_value={"rev": "b" * 40}) as tack,
            patch.object(home, "immutable_data") as evaluate,
        ):
            with self.assertRaisesRegex(ValueError, "different commit"):
                home.release_data(self.tag)
        tack.assert_called_once_with(self.tag)
        evaluate.assert_not_called()

    def test_explicit_release_rejects_version_downgrades(self):
        home.make_template(ROOT, {**INFO, "releaseTag": self.tag}, self.root, LOCK)
        candidate = {**INFO, "version": "0.1.0", "rev": "b" * 40, "releaseTag": "v0.1.0"}
        with patch.object(home, "release_data", return_value=(candidate, LOCK)):
            with self.assertRaisesRegex(ValueError, "would downgrade"):
                home.available(self.root, selected_release="v0.1.0")
