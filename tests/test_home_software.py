"""Exercise Nami software selections through Foundation's profile transaction."""
import contextlib
import io
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import ANY, call, patch

from scripts import home


class HomeSoftwareTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.root = self.base / "home-manager"
        self.root.mkdir()
        self.profile = self.root / "profile.json"
        self.profile.write_text(' {"schema":4,"packages":["wezterm"],"roles":["developer"],"customMeta":true}\n')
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
            home.write_json(self.profile, {"schema": 4, "softwarePackages": value})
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
            patch.object(home, "software_inventory", return_value={"packages": {}}),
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
            self.assertEqual(run.call_args_list, [call(["nh", "home", "switch", "--no-specialisation", "--diff", "never", str(self.activation)])] * 3)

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
            patch.object(home, "software_inventory", return_value={"packages": {}}),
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
            patch.object(home, "software_inventory", return_value={"packages": {}}),
            patch.object(home, "previous_generation", return_value=previous),
            patch.object(home, "build", return_value=self.activation),
            patch.object(home, "prepare_generation"),
            patch.object(home, "run", side_effect=[failure, None]) as run,
            self.assertRaises(subprocess.CalledProcessError),
        ):
            home.edit_software(self.root, "install", "ripgrep")
        self.assertEqual(self.profile.read_bytes(), original)
        self.assertEqual(run.call_args_list, [
            call(["nh", "home", "switch", "--no-specialisation", "--diff", "never", str(self.activation)]),
            call([str(previous / "activate")], env=ANY),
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

    def test_legacy_inventory_matches_declared_or_observed_application_identity(self):
        original = home.read_json(self.profile)
        home.write_json(self.profile, {**original, "softwarePackages": ["firefox", "ripgrep"]})
        source = "/nix/store/catalog-source"
        declarations = {"nix": ["firefox", "neovim"], "host": ["lutris", "steam"],
                        "flatpak": ["com.github.tchx84.Flatseal", "net.lutris.Lutris"]}
        with (
            patch.object(home, "software_eval", return_value=json.dumps({"source": source, "declarations": declarations})),
            patch.object(home, "installed_flatpaks", return_value={
                "user": {"com.github.tchx84.Flatseal", "org.mozilla.firefox", "project.SimilarSteamName"},
                "system": {"com.github.tchx84.Flatseal", "net.lutris.Lutris"},
            }),
            patch.object(home.os, "access", return_value=False),
        ):
            self.assertEqual(home.software_inventory(self.root), {"source": source, "packages": {
                "firefox": ["software-center", "foundation-profile", "user-flatpak"],
                "ripgrep": ["software-center"],
                "neovim": ["foundation-profile"],
                "flatseal": ["foundation-flatpak", "system-flatpak"],
                "lutris": ["system-flatpak"],
            }})

    def test_inventory_detects_installed_dakota_and_chairlift_tools(self):
        source = "/nix/store/catalog-source"
        devcontainer = self.base / "devcontainer"
        just = self.base / "just"
        just.touch(mode=0o755)
        declarations = {"host": ["devcontainer", "just", "unrecognized"]}
        with (
            patch.object(home, "software_eval", return_value=json.dumps({"source": source, "declarations": declarations})),
            patch.object(home, "installed_flatpaks", return_value={"user": set(), "system": set()}),
            patch.dict(home.SOFTWARE_HOST_BINARIES, {"devcontainer": devcontainer, "just": just}),
            patch.object(home, "build") as build,
        ):
            self.assertEqual(home.software_inventory(self.root)["packages"], {"just": ["host"]})

            devcontainer.touch(mode=0o644)
            self.assertEqual(home.software_inventory(self.root)["packages"], {"just": ["host"]})
            devcontainer.chmod(0o755)
            self.assertEqual(home.software_inventory(self.root)["packages"], {
                "devcontainer": ["host"],
                "just": ["host"],
            })
            for attribute in ("devcontainer", "just"):
                with self.subTest(attribute=attribute), self.assertRaisesRegex(ValueError, "already supplied"):
                    home.edit_software(self.root, "install", attribute)
            build.assert_not_called()

    def test_image_providers_override_stale_selections_and_reserve_missing_defaults(self):
        original = home.read_json(self.profile)
        home.write_json(self.profile, {**original, "softwarePackages": ["git", "ripgrep", "tmux", "distroshelf"]})
        binaries = self.base / "usr" / "bin"
        binaries.mkdir(parents=True)
        (binaries / "git").touch(mode=0o755)
        prefix = self.base / "homebrew" / "opt"
        formula = prefix / "tmux"
        formula.mkdir(parents=True)
        (formula / "INSTALL_RECEIPT.json").touch()
        stock = {"git": {"binary": "git"}, "tmux": {"brew": "tmux"},
                 "ghostty": {"binary": "ghostty"}, "distroshelf": {"flatpak": "com.ranfdev.DistroShelf"},
                 "devcontainer": {"brewCommand": "devcontainer"}}
        response = {"source": "/nix/store/source", "declarations": {"stockPackages": stock}}
        with (
            patch.object(home, "software_eval", return_value=json.dumps(response)),
            patch.object(home, "SOFTWARE_IMAGE_BIN", binaries),
            patch.object(home, "SOFTWARE_BREW_OPT", prefix),
            patch.object(home, "installed_flatpaks", return_value={"user": set(), "system": {"com.ranfdev.DistroShelf"}}),
        ):
            self.assertEqual(home.software_inventory(self.root)["packages"], {
                "ripgrep": ["software-center"], "git": ["host"], "tmux": ["host"], "distroshelf": ["system-flatpak"],
            })
            for name in ("devcontainer", "ghostty"):
                with self.assertRaisesRegex(ValueError, "OS image"):
                    home.edit_software(self.root, "install", name)
            chairlift_cli = prefix.parent / "bin" / "devcontainer"
            chairlift_cli.parent.mkdir()
            chairlift_cli.touch(mode=0o755)
            self.assertEqual(home.software_inventory(self.root)["packages"]["devcontainer"], ["host"])
            self.assertEqual(home.software_packages(self.root)[1], ["distroshelf", "git", "ripgrep", "tmux"])

    def test_image_command_is_an_executable_from_immutable_usr(self):
        binaries = self.base / "usr" / "bin"
        binaries.mkdir(parents=True)
        (binaries / "foo").touch(mode=0o755)
        writable = self.base / "user-tool"
        writable.touch(mode=0o755)
        (binaries / "bar").symlink_to(writable)
        (binaries / "missing-executable-bit").touch()
        with patch.object(home, "SOFTWARE_IMAGE_BIN", binaries):
            self.assertTrue(home.image_command_present("foo"))
            for command in ("bar", "missing", "missing-executable-bit", None, "../user-tool", "/usr/bin/foo"):
                self.assertFalse(home.image_command_present(command))

    def test_catalog_changes_reject_install_and_removal_before_build(self):
        home.write_json(self.profile, {**home.read_json(self.profile), "softwarePackages": ["ripgrep"]})
        original = self.profile.read_bytes()
        old = "/nix/store/old-source"
        new = "/nix/store/new-source"
        with (
            patch.object(home, "software_eval", return_value=json.dumps({"source": new, "declarations": {}})),
            patch.object(home, "software_source", return_value=new),
            patch.object(home, "build") as build,
        ):
            for action, attribute in (("install", "hello"), ("remove", "ripgrep"), ("install", "ripgrep")):
                with self.subTest(action=action, attribute=attribute), self.assertRaisesRegex(ValueError, "catalog changed"):
                    home.edit_software(self.root, action, attribute, catalog_source=old)
            build.assert_not_called()
        self.assertEqual(self.profile.read_bytes(), original)

    def test_nami_selections_profile_and_observed_scopes_are_distinct(self):
        home.write_json(self.profile, {**home.read_json(self.profile), "softwarePackages": ["ripgrep"]})
        response = {
            "source": "/nix/store/example-source",
            "declarations": {
                "nix": ["ripgrep", "firefox"], "formula": ["tool"],
                "nami": ["claude-desktop"], "flatpak": ["org.example.Example"],
            },
            "flatpakIds": {"example": "org.example.Example"},
        }
        observed = [
            {"attr": "ripgrep@15", "for": "you"}, {"attr": "formula:tool", "for": "everyone"},
            {"attr": "nixpkgs:jq", "for": "you"}, {"attr": "flathub:org.example.Example", "for": "you"},
            {"attr": "flathub:org.unknown.Other", "name": "firefox"}, {"attr": "pypi:ruff"},
        ]
        with (
            patch.object(home, "software_eval", return_value=json.dumps(response)) as evaluate,
            patch.object(home, "installed_flatpaks", return_value={"user": set(), "system": set()}),
            patch.object(home.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, json.dumps(observed))) as run,
            patch.object(home, "build", return_value=self.activation) as build,
        ):
            self.assertEqual(home.software_inventory(self.root)["packages"], {
                "ripgrep": ["nami-selection", "user-nami"],
                "firefox": ["foundation-profile"],
                "tool": ["foundation-homebrew", "system-nami"],
                "claude-desktop": ["foundation-nami"],
                "example": ["user-nami", "foundation-flatpak"],
                "jq": ["user-nami"],
            })
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0], ["nami", "list", "--json"])
            for name in ("firefox", "claude-desktop", "tool", "jq", "example"):
                with self.subTest(name=name), self.assertRaisesRegex(ValueError, "already supplied"):
                    home.edit_software(self.root, "install", name)
            build.assert_not_called()
            self.assertNotIn("import target.lib.inputs.nixpkgs", evaluate.call_args.args[1])
            home.edit_software(self.root, "install", "firefox-bin", check=True)
            build.assert_called_once()

    def test_installed_nami_is_optional_on_older_hosts(self):
        for failure in (FileNotFoundError(), subprocess.CalledProcessError(1, "nami")):
            with patch.object(home.subprocess, "run", side_effect=failure):
                self.assertEqual(home.installed_nami(), [])

    def test_install_checks_personal_home_packages_without_resolving_nixpkgs(self):
        response = {"source": "/nix/store/example-source", "declarations": {}, "inHome": True}
        with (
            patch.object(home, "software_eval", return_value=json.dumps(response)) as evaluate,
            patch.object(home, "installed_flatpaks", return_value={"user": set(), "system": set()}),
            patch.object(home, "build") as build,
        ):
            with self.assertRaisesRegex(ValueError, "already supplied"):
                home.edit_software(self.root, "install", "jq")
            evaluate.assert_called_once()
            self.assertIn("homeConfig.home.packages", evaluate.call_args.args[1])
            self.assertNotIn("import target.lib.inputs.nixpkgs", evaluate.call_args.args[1])
            build.assert_not_called()

    def test_remove_drops_only_the_explicit_selection_even_when_nami_owns_it(self):
        home.write_json(self.profile, {**home.read_json(self.profile), "softwarePackages": ["ripgrep"]})

        def build(stage, *, normalize):
            self.assertEqual(home.software_packages(stage)[1], [])
            return self.activation

        with (
            patch.object(home, "installed_nami") as observed,
            patch.object(home, "software_source"),
            patch.object(home, "build", side_effect=build) as built,
        ):
            home.edit_software(self.root, "remove", "ripgrep", check=True)
            observed.assert_not_called()
            built.assert_called_once()
        self.assertEqual(home.software_packages(self.root)[1], ["ripgrep"])
