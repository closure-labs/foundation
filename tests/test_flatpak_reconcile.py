import sys
import unittest
from pathlib import Path
from subprocess import CalledProcessError, CompletedProcess
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from flatpak_reconcile import reconcile


class FlatpakReconcile(unittest.TestCase):
    def test_only_missing_selected_user_apps_are_forgotten(self):
        installed = {"appId": "dev.example.Installed", "commit": "abc"}
        missing = {"appId": "dev.example.Missing", "commit": "def"}
        pinned_branch = {"appId": "dev.example.Installed//beta", "commit": "ghi"}
        unselected = {"appId": "dev.example.Removed", "origin": "other"}
        previous = {
            "version": 2,
            "packages": [installed, missing, pinned_branch, unselected],
            "remotes": [{"name": "flathub"}],
            "overrides": {"settings": {"dev.example.Installed": {}}},
        }
        selected = {"packages": [installed, missing, pinned_branch]}
        stdout = "dev.example.Installed/x86_64/stable\n"
        with patch("flatpak_reconcile.subprocess.run", return_value=CompletedProcess([], 0, stdout)) as run:
            actual = reconcile("flatpak", previous, selected)
        run.assert_called_once_with(
            ["flatpak", "--user", "list", "--app", "--columns=ref:full"],
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(actual, {**previous, "packages": [installed, unselected]})
        self.assertEqual(previous["packages"], [installed, missing, pinned_branch, unselected])

    def test_legacy_string_records_and_qualified_refs(self):
        previous = {"packages": ["app/dev.example.App/x86_64/beta", "dev.example.Absent"]}
        selected = {"packages": [{"appId": app} for app in previous["packages"]]}
        stdout = "app/dev.example.App/x86_64/beta\n"
        with patch("flatpak_reconcile.subprocess.run", return_value=CompletedProcess([], 0, stdout)):
            self.assertEqual(reconcile("flatpak", previous, selected), {"packages": ["app/dev.example.App/x86_64/beta"]})

    def test_first_install_uses_provider_logic_without_a_probe(self):
        with patch("flatpak_reconcile.subprocess.run") as run:
            self.assertEqual(reconcile("flatpak", {}, {"packages": [{"appId": "dev.example.New"}]}), {})
        run.assert_not_called()

    def test_probe_failure_propagates(self):
        state = {"packages": ["dev.example.App"]}
        with patch("flatpak_reconcile.subprocess.run", side_effect=CalledProcessError(1, ["flatpak"])):
            with self.assertRaises(CalledProcessError):
                reconcile("flatpak", state, state)


if __name__ == "__main__":
    unittest.main()
