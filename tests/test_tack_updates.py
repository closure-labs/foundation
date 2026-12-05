"""Dependency proposals retain pinned scope and restore files on failure."""
import importlib.util
import json
from pathlib import Path
import subprocess
import tempfile
import tomllib
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("update_locks", ROOT / "scripts/update-locks.py")
UPDATE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATE)
REVIEW_SPEC = importlib.util.spec_from_file_location("rolling_proposal", ROOT / "scripts/check-rolling-proposal.py")
REVIEW = importlib.util.module_from_spec(REVIEW_SPEC)
REVIEW_SPEC.loader.exec_module(REVIEW)
REVISION = "b" * 40


class TackUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        (self.root / ".tack").mkdir()
        self.pins = self.root / ".tack/pins.toml"
        self.pins.write_bytes((ROOT / ".tack/pins.toml").read_bytes())
        self.lock = self.root / ".tack/pins.lock.json"
        self.lock.write_bytes((ROOT / ".tack/pins.lock.json").read_bytes())
        self.before = self.pins.read_bytes(), self.lock.read_bytes()

    def write_exact(self, pin, revision):
        group, repository = UPDATE.FIXED[pin]
        url = f"github:{repository}/{revision}"
        locked = json.loads(self.lock.read_text())
        locked["$declared"][pin] = url
        locked[pin]["rev"] = revision
        self.lock.write_text(json.dumps(locked))
        return group, url

    def test_each_fixed_pin_uses_tack_and_preserves_other_declarations(self):
        for pin in UPDATE.FIXED:
            with self.subTest(pin=pin):
                self.pins.write_bytes(self.before[0])
                self.lock.write_bytes(self.before[1])
                def resolve(command, **kwargs):
                    self.assertEqual(command, [*UPDATE.TACK, "update", pin])
                    self.assertEqual(kwargs, {"cwd": self.root, "check": True})
                    group, url = self.write_exact(pin, REVISION)
                    expected = tomllib.loads(self.before[0].decode())
                    expected["inputs"][group][pin]["url"] = url
                    self.assertEqual(tomllib.loads(self.pins.read_text()), expected)
                with patch.object(UPDATE.subprocess, "run", side_effect=resolve) as run:
                    UPDATE.update_exact(self.root, pin, REVISION)
                    run.assert_called_once()
                with patch.object(UPDATE.subprocess, "run") as run:
                    UPDATE.update_exact(self.root, pin, REVISION)
                    run.assert_not_called()

    def test_invalid_revision_never_invokes_tack(self):
        with patch.object(UPDATE.subprocess, "run") as run, self.assertRaisesRegex(ValueError, "full lowercase"):
            UPDATE.update_exact(self.root, "devenv", "refs/heads/main")
        run.assert_not_called()

    def test_failed_or_wrong_lock_rolls_back_both_files(self):
        for failure in (None, subprocess.CalledProcessError(1, ["tack"])):
            with self.subTest(failure=failure):
                def resolve(*_args, **_kwargs):
                    self.write_exact("devenv", "c" * 40)
                    if failure:
                        raise failure
                with patch.object(UPDATE.subprocess, "run", side_effect=resolve):
                    with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                        UPDATE.update_exact(self.root, "devenv", REVISION)
                self.assertEqual((self.pins.read_bytes(), self.lock.read_bytes()), self.before)

    def test_rolling_keeps_gen_aligned_and_restores_both_on_failure(self):
        with patch.object(UPDATE.subprocess, "check_output", return_value=REVISION):
            with patch.object(UPDATE.subprocess, "run", side_effect=[None, subprocess.CalledProcessError(1, ["tack"])]) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    UPDATE.update(self.root)
        self.assertEqual([call.args[0] for call in run.call_args_list], [
            [*UPDATE.TACK, "update", "--exclude", "gen,tooling,devenv,import-tree,tack-tool"],
            [*UPDATE.TACK, "update", "gen"],
        ])
        self.assertEqual((self.pins.read_bytes(), self.lock.read_bytes()), self.before)

    def test_approved_or_queued_proposal_is_protected(self):
        for review, queued, protected in (("APPROVED", False, 42), (None, True, 42), ("REVIEW_REQUIRED", False, None)):
            with self.subTest(review=review, queued=queued):
                proposal = {"number": 42, "isCrossRepository": False, "reviewDecision": review, "isInMergeQueue": queued}
                fork = {**proposal, "number": 43, "isCrossRepository": True, "reviewDecision": "APPROVED"}
                result = REVIEW.protected_proposal({"pageInfo": {"hasNextPage": False}, "nodes": [fork, proposal]})
                self.assertEqual(result, protected)

    def test_proposal_status_refuses_incomplete_results(self):
        with self.assertRaisesRegex(ValueError, "incomplete results"):
            REVIEW.protected_proposal({"pageInfo": {"hasNextPage": True}, "nodes": []})

    def test_workflow_separates_nix_evaluation_from_publishing_token(self):
        workflow = (ROOT / ".github/workflows/lock-update.yml").read_text()
        resolve, propose = workflow.split("\n  propose:\n")
        self.assertIn("python3 tests/check-tack-pins.py", resolve)
        self.assertNotIn("bash tests/nix-check.sh", resolve)
        self.assertIn("GITHUB_TOKEN: ${{ github.token }}", resolve)
        self.assertNotIn("DECIDER_KEY", resolve)
        self.assertIn("secrets.DECIDER_KEY", propose)
        self.assertNotIn("nix run", propose)
        self.assertNotIn("nix develop", propose)
        self.assertIn("name: tack-proposal-\x24{{ github.run_attempt }}", resolve)
        self.assertIn("name: tack-proposal-\x24{{ github.run_attempt }}", propose)
        self.assertLess(resolve.index("scripts/check-rolling-proposal.py"), resolve.index("Resolve input changes with Tack"))
        self.assertLess(propose.index("scripts/check-rolling-proposal.py"), propose.index("Create repository-scoped Decider token"))
        self.assertIn("env.UPDATE_MODE == 'rolling'", propose)
        self.assertNotIn("package-ecosystem: nix", (ROOT / ".github/dependabot.yml").read_text())


if __name__ == "__main__":
    unittest.main()
