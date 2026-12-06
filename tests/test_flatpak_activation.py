import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import flatpak_activation as flatpak


class FlatpakActivation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.unit = Path(temporary.name) / flatpak.UNIT
        self.unit.touch()
        self.state = {
            "LoadState": "loaded",
            "FragmentPath": str(self.unit),
            "NeedDaemonReload": "no",
            "Result": "success",
            "ExecMainStatus": "0",
            flatpak.STARTED: "10",
            flatpak.FINISHED: "20",
        }

    def test_completed_switch_never_starts_unit_again(self):
        for status in ("success", "exit-code"):
            with (
                self.subTest(result=status),
                patch.object(flatpak, "unit_state", return_value={**self.state, "Result": status}),
                patch.object(flatpak.subprocess, "run") as run,
            ):
                if status == "success":
                    flatpak.finish_activation("systemctl", 1, self.unit)
                else:
                    with self.assertRaisesRegex(ValueError, "service failed"):
                        flatpak.finish_activation("systemctl", 1, self.unit)
                run.assert_not_called()

    def test_unchanged_unit_starts_once_and_reports_its_outcome(self):
        before = {**self.state, flatpak.STARTED: "1", flatpak.FINISHED: "2"}
        with (
            patch.object(flatpak, "unit_state", side_effect=[before, self.state]),
            patch.object(flatpak.subprocess, "run") as run,
        ):
            flatpak.finish_activation("systemctl", 1, self.unit)
        run.assert_called_once_with(["systemctl", "--user", "start", flatpak.UNIT], check=True, timeout=900)
        with (
            patch.object(flatpak, "unit_state", return_value=before),
            patch.object(flatpak.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "systemctl")) as run,
            self.assertRaises(subprocess.CalledProcessError),
        ):
            flatpak.finish_activation("systemctl", 1, self.unit)
        run.assert_called_once()

    def test_smoke_requires_completed_execution_and_desired_user_refs(self):
        manifest = {"enabled": True, "unit": str(self.unit), "refs": ["dev.example.App//stable"]}
        with patch.object(flatpak, "unit_state", return_value=self.state):
            with patch.object(flatpak, "installed_refs", return_value={"dev.example.App//beta"}):
                with self.assertRaisesRegex(ValueError, "dev.example.App//stable"):
                    flatpak.verify_generation("systemctl", "flatpak", manifest)
            with patch.object(flatpak, "installed_refs", return_value={"dev.example.App//stable"}):
                flatpak.verify_generation("systemctl", "flatpak", manifest)
        for state in (
            {**self.state, flatpak.FINISHED: "0"},
            {**self.state, "NeedDaemonReload": "yes"},
        ):
            with (
                patch.object(flatpak, "unit_state", return_value=state),
                patch.object(flatpak, "installed_refs") as refs,
                self.assertRaises(ValueError),
            ):
                flatpak.verify_generation("systemctl", "flatpak", manifest)
            refs.assert_not_called()
