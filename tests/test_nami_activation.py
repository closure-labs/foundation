import importlib.util
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "modules/providers/nami/_activate.py"
spec = importlib.util.spec_from_file_location("nami_activation", MODULE)
activation = importlib.util.module_from_spec(spec)
spec.loader.exec_module(activation)

PERSONAL = b"// my tools\nfrom nixpkgs import git\nuser ada {\n  packages {\n    git\n  }\n}\n"
SET = b"from nixpkgs import jq\nsetup foundation {\n  packages {\n    jq\n  }\n}\n"


class NamiActivation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name)
        self.user = self.home / "config/nami/user.nami"
        self.user.parent.mkdir(parents=True)
        self.packages = self.user.with_name("foundation.nami")
        self.source = self.home / "source.nami"
        self.source.write_bytes(SET)
        self.calls = []
        self.fail = None
        self.enterContext(patch.dict(os.environ, {
            "HOME": str(self.home),
            "XDG_CONFIG_HOME": str(self.home / "config"),
            "NAMI_ROOT": str(self.home / "root"),
            "NAMI_NO_MIGRATE": "1",
            "FOUNDATION_NAMI_UPGRADE": "0",
        }))
        self.enterContext(patch.object(os, "geteuid", return_value=1000))

    def command(self, argv, *, check, input=None, stdout=None, stdin=None):
        self.assertTrue(check)
        args = argv[1:]
        self.calls.append(args)
        if args[0] == "apply":
            self.assertEqual(stdin, subprocess.DEVNULL)
        if self.fail == args[0] and args[-1] != "-":
            raise subprocess.CalledProcessError(4, argv)
        if args == ["config", "--user", "path"]:
            return subprocess.CompletedProcess(argv, 0, os.fsencode(self.user) + b"\n")
        if args == ["config", "--file", "-", "add", "packages", "./foundation.nami"]:
            if b"./foundation.nami" not in input:
                if b"packages {" not in input:
                    input = input[:-2] + b"  packages {\n  }\n}\n"
                input = input.replace(b"packages {", b"packages {\n    ./foundation.nami")
            return subprocess.CompletedProcess(argv, 0, input)
        return subprocess.CompletedProcess(argv, 0)

    def switch(self):
        with patch.object(subprocess, "run", side_effect=self.command):
            activation.activate("/bin/nami", self.source, "ada")

    def test_repeated_switch_keeps_personal_packages_and_lock(self):
        self.user.write_bytes(PERSONAL)
        self.user.chmod(0o640)
        lock = self.user.with_name("nami.lock")
        lock.write_bytes(b"existing versions")
        self.switch()
        first = self.user.stat().st_ino
        self.source.write_bytes(SET.replace(b"jq", b"curl"))
        self.switch()
        self.assertEqual(first, self.user.stat().st_ino)
        self.assertEqual(self.user.stat().st_mode & 0o777, 0o640)
        self.assertEqual(self.user.read_bytes().replace(b"    ./foundation.nami\n", b""), PERSONAL)
        self.assertIn(b"curl", self.packages.read_bytes())
        self.assertNotIn(b"jq", self.packages.read_bytes())
        self.assertEqual(lock.read_bytes(), b"existing versions")
        self.assertEqual(self.calls[-2:], [
            ["check", "--base", str(self.user.parent), str(self.user)], ["apply", "--user"],
        ])
        self.assertNotIn(["update", "--refresh"], self.calls)

    def test_only_explicit_upgrade_refreshes_and_re_resolves(self):
        os.environ["FOUNDATION_NAMI_UPGRADE"] = "1"
        self.switch()
        self.assertIn(b"user ada {\n  keep-settings false", self.user.read_bytes())
        self.assertEqual(self.calls[-4:], [
            ["update", "--refresh"],
            ["check", "--base", str(self.user.parent), "-"],
            ["check", "--base", str(self.user.parent), str(self.user)],
            ["apply", "--user", "--upgrade"],
        ])

    def test_legacy_path_and_config_repo_symlink(self):
        self.user = self.home / "user.nami"
        target = self.home / "repo/ada/user.nami"
        target.parent.mkdir(parents=True)
        target.write_bytes(PERSONAL)
        self.user.symlink_to(target.relative_to(self.home))
        self.switch()
        self.assertTrue(self.user.is_symlink())
        self.assertIn(b"./foundation.nami", target.read_bytes())
        self.assertTrue(target.with_name("foundation.nami").exists())
        self.assertFalse(self.home.joinpath("foundation.nami").exists())

    def test_never_replace_personal_or_edited_set_or_follow_its_symlink(self):
        self.user.write_bytes(PERSONAL)
        for body in [b"personal", activation.managed(SET) + b"// my edit"]:
            self.packages.write_bytes(body)
            with self.assertRaises(ValueError):
                self.switch()
            self.assertEqual(self.packages.read_bytes(), body)
        self.packages.unlink()
        self.packages.symlink_to(self.user)
        with self.assertRaises(ValueError):
            self.switch()
        self.assertTrue(self.packages.is_symlink())
        self.assertEqual(self.user.read_bytes(), PERSONAL)

    def test_check_and_apply_failure_restore_files(self):
        for self.fail in ["check", "apply"]:
            with self.subTest(command=self.fail):
                with self.assertRaises(subprocess.CalledProcessError):
                    self.switch()
                self.assertFalse(self.user.exists())
                self.assertFalse(self.packages.exists())
                self.user.write_bytes(PERSONAL)
                before = activation.managed(SET.replace(b"jq", b"old"))
                self.packages.write_bytes(before)
                with self.assertRaises(subprocess.CalledProcessError):
                    self.switch()
                self.assertEqual(self.user.read_bytes(), PERSONAL)
                self.assertEqual(self.packages.read_bytes(), before)
                self.user.unlink()
                self.packages.unlink()

    def test_missing_file_does_not_erase_existing_profile(self):
        (self.home / ".local/state/nami/profile").mkdir(parents=True)
        with self.assertRaisesRegex(ValueError, "nami export"):
            self.switch()
        self.assertFalse(self.user.exists())

    @unittest.skipUnless(os.getenv("NAMI_TEST_CLI"), "set NAMI_TEST_CLI to validate with Nami")
    def test_real_config_check_and_merged_packages_without_daemon(self):
        cli = os.environ["NAMI_TEST_CLI"]
        run = subprocess.run

        def offline(argv, **kwargs):
            if argv[1:] == ["apply", "--user"]:
                return subprocess.CompletedProcess(argv, 0)
            self.assertIn(argv[1], {"config", "check"})
            return run(argv, **kwargs)

        with patch.object(subprocess, "run", side_effect=offline):
            activation.activate(cli, self.source, "ada")
            self.assertIn(b"keep-settings false", self.user.read_bytes())
            self.assertEqual(self.user.read_bytes().count(b"./foundation.nami"), 1)
            self.user.write_bytes(PERSONAL)
            activation.activate(cli, self.source, "ada")
            activation.activate(cli, self.source, "ada")
        merged = json.loads(subprocess.check_output([cli, "show", "--flat", "--json", self.user]))
        self.assertCountEqual(merged["packages"], ["jq", "git"])
        self.assertTrue(self.user.read_bytes().startswith(b"// my tools"))


if __name__ == "__main__":
    unittest.main()
