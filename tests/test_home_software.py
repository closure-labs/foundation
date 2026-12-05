"""Exercise software-center selections through Foundation's profile transaction."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import call, patch

from scripts import home


class HomeSoftwareTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "home-manager"
        self.root.mkdir()
        self.profile = self.root / "profile.json"
        self.profile.write_text(' {"schema":3,"packages":["wezterm"],"roles":["developer"],"customMeta":true}\n')
        (self.root / "customize.nix").write_text("{ pkgs, ... }: { home.packages = [ pkgs.jq ]; }\n")
        (self.root / "flake.lock").write_text("consumer lock")
        self.activation = self.base / "candidate"

    def test_cli_lists_only_managed_packages_json(self):
        original = home.read_json(self.profile)
        self.assertEqual(home.software_packages(self.root)[1], [])
        home.write_json(self.profile, {**original, "softwarePackages": ["ripgrep", "kdePackages.kate"]})
        output = io.StringIO()
        with (
            patch.object(home.sys, "argv", ["foundation home", "software", "list"]),
            patch.object(home, "config_root", return_value=self.root),
            patch.object(home.os, "geteuid", return_value=1000),
            contextlib.redirect_stdout(output),
        ):
            self.assertEqual(home.main(), 0)
        self.assertEqual(json.loads(output.getvalue()), ["kdePackages.kate", "ripgrep"])

    def test_invalid_identifiers_and_manifest_are_rejected(self):
        with patch.object(home, "locked") as lock:
            for value in ("release#hello", "a..b", "${pkgs.hello}", "a/b", "hello\n", "-hello", "a" * 256):
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, "Nixpkgs attribute path"):
                    home.edit_software(self.root, "install", value)
            lock.assert_not_called()
        for value in (["hello", "hello"], ["hello", False], "hello"):
            home.write_json(self.profile, {"schema": 3, "softwarePackages": value})
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "softwarePackages list"):
                home.software_packages(self.root)

    def test_install_and_remove_commit_only_the_profile(self):
        original = home.read_json(self.profile)
        personal = self.root / "customize.nix"
        consumer_lock = self.root / "flake.lock"
        retained = {path: (path.read_bytes(), path.stat().st_ino) for path in (personal, consumer_lock)}
        built = []

        def build(stage, *, normalize=True):
            self.assertFalse(normalize)
            self.assertEqual((stage / "customize.nix").read_bytes(), retained[personal][0])
            built.append(home.read_json(stage / "profile.json"))
            self.assertNotEqual(built[-1], home.read_json(self.profile))
            return self.activation

        with (
            patch.object(home, "software_source"),
            patch.object(home, "previous_generation", return_value=None),
            patch.object(home, "prepare_generation") as prepare,
            patch.object(home, "build", side_effect=build),
            patch.object(home, "run") as run,
            patch.dict(os.environ, XDG_CONFIG_HOME=str(self.base)),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            home.edit_software(self.root, "install", "ripgrep")
            home.edit_software(self.root, "install", "kdePackages.kate")
            home.edit_software(self.root, "install", "ripgrep")
            home.edit_software(self.root, "remove", "jq")
            home.edit_software(self.root, "remove", "ripgrep")
            self.assertEqual(prepare.call_args_list, [call(self.activation)] * 3)
            self.assertEqual(run.call_args_list, [call([str(self.activation / "activate")])] * 3)

        self.assertEqual(built, [
            {**original, "softwarePackages": ["ripgrep"]},
            {**original, "softwarePackages": ["kdePackages.kate", "ripgrep"]},
            {**original, "softwarePackages": ["kdePackages.kate"]},
        ])
        self.assertEqual(home.read_json(self.profile), built[-1])
        self.assertEqual(home.read_json(self.base / "finite/profile.json"), built[-1])
        for path, (content, inode) in retained.items():
            self.assertEqual(path.read_bytes(), content)
            self.assertEqual(path.stat().st_ino, inode)

    def test_unsuccessful_build_and_build_only_leave_live_configuration_intact(self):
        digest = home.tree_digest(self.root)
        with (
            patch.object(home, "software_source"),
            patch.object(home, "prepare_generation") as prepare,
            patch.object(home, "commit_stage") as commit,
            patch.object(home, "build", side_effect=[ValueError("package unavailable"), self.activation]) as build,
        ):
            with self.assertRaisesRegex(ValueError, "package unavailable"):
                home.edit_software(self.root, "install", "missingPackage")
            home.edit_software(self.root, "install", "ripgrep", check=True)
            self.assertEqual(build.call_count, 2)
            prepare.assert_not_called()
            commit.assert_not_called()
        self.assertEqual(home.tree_digest(self.root), digest)

    def test_failed_activation_restores_original_profile_and_generation(self):
        original = self.profile.read_bytes()
        previous = self.base / "previous"
        failure = subprocess.CalledProcessError(1, "activate")
        with (
            patch.object(home, "software_source"),
            patch.object(home, "previous_generation", return_value=previous),
            patch.object(home, "build", return_value=self.activation),
            patch.object(home, "prepare_generation"),
            patch.object(home, "run", side_effect=[failure, None]) as run,
            self.assertRaises(subprocess.CalledProcessError),
        ):
            home.edit_software(self.root, "install", "ripgrep")
        self.assertEqual(self.profile.read_bytes(), original)
        self.assertEqual(run.call_args_list, [
            call([str(self.activation / "activate")]),
            call([str(previous / "activate")]),
        ])

    def test_source_resolves_from_the_consumers_locked_foundation(self):
        with patch.object(home, "capture", return_value="/nix/store/example-source") as capture:
            self.assertEqual(home.software_source(self.root), "/nix/store/example-source")
        command = capture.call_args.args[0]
        self.assertIn("--no-update-lock-file", command)
        self.assertIn(str(self.root), command[-1])
        self.assertIn("root.inputs.foundation or root", command[-1])
        self.assertIn("target.lib.profileCapabilities.softwarePackages", command[-1])
        self.assertIn("target.lib.inputs.nixpkgs.outPath", command[-1])
        with patch.object(home, "capture", return_value="github:NixOS/nixpkgs"), self.assertRaisesRegex(ValueError, "source path"):
            home.software_source(self.root)
