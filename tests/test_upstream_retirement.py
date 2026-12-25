"""Offline tests of the retirement worker against a copy of tracked source."""
from contextlib import chdir
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("retire", ROOT / ".github/upstream/prepare.py")
worker = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(worker)
YQ = Path("modules/providers/nixpkgs/_yq.nix")
ACTIVATION = Path("modules/home/activation/_home.nix")
CHROMIUM = Path("modules/apps/ungoogled-chromium/_home.nix")
GRAPH = Path("modules/ci/_graph.json")


class Retirement(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(TemporaryDirectory())
        self.enterContext(chdir(tmp))
        for path in (worker.LOCK, Path(".tack/pins.toml"), Path("flake.lock"), Path("flake.nix"),
                     Path("docs/API.md"), Path("docs/CONFIGURATION.md"), Path("tests/check-tack-pins.py"),
                     YQ, YQ.with_name("_yq-x-net.patch"), ACTIVATION, CHROMIUM, GRAPH,
                     Path("modules/ci/_checks.nix")):
            if (ROOT / path).is_file():
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_bytes((ROOT / path).read_bytes())
        self.lock = json.loads(worker.LOCK.read_text())

    def apply(self, key):
        with patch.object(worker.subprocess, "run") as build:
            worker.prepare(key)
            self.assertIn("--no-write-lock-file", build.call_args.args[0])
            self.assertTrue(build.call_args.kwargs["check"])
        self.assertEqual(worker.RECIPES[key](json.loads(worker.LOCK.read_text())), {})

    def test_activation_requires_fix_in_the_actual_pin(self):
        if "home-manager/issues/9598" not in ACTIVATION.read_text():
            self.assertEqual(worker.activation(self.lock), {})
            return
        fix = "a" * 40
        with patch.object(worker, "merged", return_value=fix), patch.object(worker, "contains") as ancestry:
            ancestry.return_value = False
            self.assertEqual(worker.activation(self.lock), {})
            self.assertIn("rev=" + ancestry.call_args.args[-1], self.lock["home-manager"]["url"])
            ancestry.return_value = True
            self.apply("foundation-activation")
        self.assertNotIn("modernize", ACTIVATION.read_text())

    def test_chromium_requires_merge_and_updates_the_guide(self):
        marker = "default = true; # 1Password/arboard#261"
        with patch.object(worker, "merged", return_value=None) as merged:
            self.assertEqual(worker.chromium(self.lock), {})
            if marker not in CHROMIUM.read_text():
                return
            merged.return_value = "a" * 40
            with patch.object(worker, "pinned_version", return_value="8.11.34"):
                self.apply("foundation-chromium")
        self.assertIn("default = false;", CHROMIUM.read_text())
        self.assertIn("useXWayland = true;", Path("docs/CONFIGURATION.md").read_text())

    def test_yq_rejects_old_go_module_and_rolls_back_failed_build(self):
        if "_yq-x-net.patch" not in YQ.read_text():
            self.assertEqual(worker.yq(self.lock), {})
            return
        with patch.object(worker, "pinned_version", return_value="4.54.1") as version:
            self.assertEqual(worker.yq(self.lock), {})
            version.return_value = "4.55.1"
            before = {path: path.read_bytes() for path in worker.yq(self.lock)}
            with patch.object(worker.subprocess, "run", side_effect=RuntimeError("build")):
                with self.assertRaisesRegex(RuntimeError, "build"):
                    worker.prepare("foundation-yq")
            self.assertEqual(before, {path: path.read_bytes() for path in before})
            self.apply("foundation-yq")
        self.assertFalse(YQ.with_name("_yq-x-net.patch").exists())
        self.assertNotIn("_yq-x-net.patch", GRAPH.read_text())
        check = Path("modules/ci/_checks.nix").read_text().split("awk '$1 == \"dep\"")[1].split("' build-info")[0]
        for dependency, valid in (("v0.59.0", False), ("v0.65.0", True), ("v0.71.1", True),
                                  ("v0.65.0-rc.1", False), ("v0.65.0\n=> other", False)):
            result = subprocess.run(["awk", '$1 == "dep"' + check], text=True,
                                    input="dep golang.org/x/net " + dependency + "\n")
            self.assertEqual(result.returncode == 0, valid)

    def test_ffmpeg_needs_both_fixes_and_retains_weekly_input(self):
        if worker.DESKTOP not in self.lock:
            self.assertEqual(worker.ffmpeg(self.lock), {})
            return
        weekly = self.lock["nixpkgs-weekly"]
        with patch.object(worker, "pinned_version", return_value="8.1.4"), patch.object(worker, "contains") as fixed:
            fixed.side_effect = [True, False]
            self.assertEqual(worker.ffmpeg(self.lock), {})
            fixed.side_effect = [True, True]
            self.apply("foundation-ffmpeg")
        updated = json.loads(worker.LOCK.read_text())
        self.assertNotIn(worker.DESKTOP, updated)
        self.assertEqual(updated["nixpkgs-weekly"], weekly)
        subprocess.run([sys.executable, "tests/check-tack-pins.py", "flake.lock", ".tack/pins.toml", worker.LOCK],
                       check=True)

    def test_rejects_ambiguous_replacement(self):
        with self.assertRaises(ValueError):
            worker.replace_once(YQ, "missing sentinel", "unsafe change")


if __name__ == "__main__":
    unittest.main()
