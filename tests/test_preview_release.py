from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import preview_release as release


SHA, BEFORE = "a" * 40, "b" * 40
BRANCH = "release-0.6"


def inventory(key, *items):
    return {"total_count": len(items), key: list(items)}


def push(branch=BRANCH, **overrides):
    repository = {"full_name": release.REPOSITORY}
    return {"id": 7, "run_number": 4, "run_attempt": 2, "workflow_id": 9, "path": release.WORKFLOW_PATH,
            "event": "push", "head_branch": branch, "head_sha": SHA, "repository": repository,
            "head_repository": repository, "status": "completed", "conclusion": "success", **overrides}


def jobs(**overrides):
    return inventory("jobs", {"name": "CI gate", "run_id": 7, "run_attempt": 2, "head_sha": SHA,
                              "status": "completed", "conclusion": "success", **overrides})


class PreviewProofTests(unittest.TestCase):
    def test_uses_latest_exact_push_and_current_gate_attempt(self):
        run = push()
        data = {f"workflows/9/runs?event=push&branch={BRANCH}&head_sha={SHA}&per_page=10":
                inventory("workflow_runs", push(id=6, run_number=3), run),
                "runs/7/attempts/2/jobs?per_page=100": jobs(), "runs/7": run}
        self.assertEqual(release.latest_push(data.__getitem__, 9, BRANCH, SHA), (7, 2))
        for endpoint, value in (("runs/7", push(run_attempt=3)),
                                ("runs/7/attempts/2/jobs?per_page=100", jobs(run_attempt=1)),
                                ("runs/7/attempts/2/jobs?per_page=100", jobs(head_sha=BEFORE))):
            with self.subTest(endpoint=endpoint, value=value), self.assertRaisesRegex(ValueError, "successful CI gate"):
                release.latest_push({**data, endpoint: value}.__getitem__, 9, BRANCH, SHA)

    def test_newer_failed_push_does_not_fall_back_to_an_older_green_run(self):
        runs = inventory("workflow_runs", push(), push(id=8, run_number=5, conclusion="failure"))
        with self.assertRaisesRegex(ValueError, "latest exact CI push"):
            release.latest_push(lambda _: runs, 9, BRANCH, SHA)

    def test_only_a_new_line_can_use_an_exact_first_parent_main_push(self):
        workflow = {"id": 9, "path": release.WORKFLOW_PATH, "state": "active"}
        scope = f"workflows/9/runs?event=push&branch={BRANCH}&per_page=1"
        data = {"workflows/check.yml": workflow, scope: inventory("workflow_runs")}
        for on_main in (True, False):
            with self.subTest(on_main=on_main), patch.object(release, "latest_push", side_effect=[None, (7, 2)]) as latest, \
                    patch.object(release, "git_commit", return_value=BEFORE) as tip, \
                    patch.object(release, "on_first_parent", return_value=on_main) as history:
                if on_main:
                    self.assertEqual(release.release_push_proof(Path.cwd(), data.__getitem__, BRANCH, SHA), ("main", (7, 2)))
                else:
                    with self.assertRaisesRegex(ValueError, "main's first-parent history"):
                        release.release_push_proof(Path.cwd(), data.__getitem__, BRANCH, SHA)
                self.assertEqual(latest.call_args.args[2:], ("main", SHA))
                tip.assert_called_once_with(Path.cwd(), release.MAIN)
                history.assert_called_once_with(Path.cwd(), SHA, BEFORE)
        with patch.object(release, "latest_push", return_value=None) as latest:
            data = {"workflows/check.yml": workflow, scope: inventory("workflow_runs", push(head_sha=BEFORE))}
            with self.assertRaisesRegex(ValueError, "Wait for an exact CI push"):
                release.release_push_proof(Path.cwd(), data.__getitem__, BRANCH, SHA)
            latest.assert_called_once()

class PreviewNotesTests(unittest.TestCase):
    def test_preview_prints_a_tip_guard_and_annotated_tag_at_the_validated_commit(self):
        with patch.object(release.subprocess, "run", return_value=subprocess.CompletedProcess([], 2)), \
                patch.object(release, "git_output") as git, patch.object(release, "git_commit", return_value=SHA), \
                patch.object(release, "prepared_notes", return_value="- Included change.\n"), \
                patch.object(release, "release_push_proof", return_value=(BRANCH, (7, 2))):
            summary = release.preview(Path.cwd(), "0.6.0", None)
            git.assert_called_once_with(Path.cwd(), "fetch", "--no-tags", "--refmap=", "origin", f"refs/heads/{BRANCH}")
            self.assertIn(f'test "$(git rev-parse --verify \'FETCH_HEAD^{{commit}}\')" = "{SHA}"', summary)
            self.assertIn(f"git tag -a v0.6.0 {SHA}", summary)
            self.assertIn("actions/runs/7/attempts/2", summary)
            self.assertIn("- Included change.", summary)

    def test_preview_rejects_existing_tags_and_remote_errors_before_fetching(self):
        for status, message in ((0, "already exists"), (128, "Could not verify")):
            with self.subTest(status=status), \
                    patch.object(release.subprocess, "run", return_value=subprocess.CompletedProcess([], status)), \
                    patch.object(release, "git_output") as git:
                with self.assertRaisesRegex(ValueError, message):
                    release.preview(Path.cwd(), "0.6.0", None)
                git.assert_not_called()

    def test_reads_fetched_commit_not_working_tree_and_requires_finished_notes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)

            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=Release test", "-c", "user.email=release@example.test",
                                                *args], cwd=root, text=True).strip()

            git("init", "-q", "--initial-branch=main")
            (root / "VERSION").write_text("0.6.0\n")
            (root / "foundation.json").write_text('{"schema":1,"version":"0.6.0"}\n')
            changelog = root / "CHANGELOG.md"
            changelog.write_text("## [Unreleased]\n\n## [0.6.0] - 2026-12-08\n\n- Included change.\n")
            git("add", ".")
            git("commit", "-qm", "Prepared release")
            ready = git("rev-parse", "HEAD")
            changelog.write_text(changelog.read_text().replace("## [Unreleased]\n", "## [Unreleased]\n\n- Pending change.\n"))
            git("commit", "-qam", "Pending notes")
            self.assertEqual(release.prepared_notes(root, "0.6.0", BRANCH, ready), "- Included change.\n")
            with self.assertRaisesRegex(ValueError, "Move the Unreleased entries"):
                release.prepared_notes(root, "0.6.0", BRANCH, git("rev-parse", "HEAD"))


if __name__ == "__main__":
    unittest.main()
