import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch


MODULE = Path(__file__).resolve().parents[1] / "modules/providers/nami/_gcroots.py"
protect = runpy.run_path(str(MODULE))["protect"]


@unittest.skipUnless(shutil.which("nix-store"), "requires Nix")
class NamiRoots(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.roots = self.home / "roots"
        self.profile = self.home / "profile"
        self.profile.symlink_to("default")
        # A private local store with no substituters. Never collect the host store.
        self.enterContext(patch.dict(os.environ, {
            "HOME": tmp.name, "NIX_REMOTE": f"local?root={tmp.name}/private",
            "NIX_CONFIG": "substituters =", "NIX_CONF_DIR": tmp.name,
        }))
        self.browser = self.add("browser")
        self.editor = self.add("editor")

    def add(self, name):
        path = self.home / name
        path.write_text(name)
        return subprocess.check_output(["nix-store", "--add", path], text=True).strip()

    def switch(self, number, paths, **extra):
        generation = self.home / f"default-{number}"
        generation.mkdir(exist_ok=True)
        generation.with_suffix(".json").write_text(json.dumps({
            "generation": number, "packages": [{"paths": paths}, {"paths": []}], **extra,
        }))
        link = self.home / "default"
        link.unlink(missing_ok=True)
        link.symlink_to(generation.name)

    def sync(self):
        protect(self.profile, self.roots)

    def registered(self, *paths):
        data = subprocess.check_output(["nix-store", "--query", "--roots", *paths], text=True,
                                       stderr=subprocess.PIPE)
        return {line.split(" -> ")[1] for line in data.splitlines()
                if line.startswith(str(self.roots) + "/active-")}

    def test_active_outputs_including_runtime_then_remove_and_undo(self):
        (self.home / ".apply.lock").touch()
        more = [self.add(name) for name in ("runtime", "home", "services", "etc")]
        expected = {self.browser, self.editor, *more}
        self.switch(1, [self.browser, self.editor, self.browser], runtime=[{"paths": more[:1]}],
                    home={"path": more[1]}, services={"path": more[2]}, etc={"path": more[3]})
        self.sync()
        self.sync()
        self.assertEqual(self.registered(*expected), expected)
        self.assertEqual(len(list(self.roots.glob("active-*"))), len(expected))
        unrelated = self.roots / "personal"
        unrelated.symlink_to(self.editor)
        self.switch(2, [self.editor])
        self.sync()
        self.assertEqual(self.registered(*expected), {self.editor})
        self.switch(3, [self.browser, self.editor])
        self.sync()
        self.assertEqual(self.registered(*expected), {self.browser, self.editor})
        self.switch(4, [])
        self.sync()
        self.assertEqual(self.registered(*expected), set())
        self.assertTrue(unrelated.is_symlink())

    def test_invalid_or_failed_switch_preserves_previous_roots(self):
        self.switch(1, [self.browser])
        self.sync()
        for invalid in (["/etc/passwd"], [self.editor + "/bin/editor"], ["--gc"], "bad", None):
            with self.subTest(invalid=invalid):
                self.switch(2, invalid)
                with self.assertRaises(ValueError):
                    self.sync()
        self.switch(2, [self.editor])
        with patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, "nix-store")):
            with self.assertRaises(subprocess.CalledProcessError):
                self.sync()
        self.assertEqual(self.registered(self.browser), {self.browser})

    def test_profile_switch_during_registration_retries_new_generation(self):
        self.switch(1, [self.browser])
        run = subprocess.run

        def switch_during_run(*args, **kwargs):
            result = run(*args, **kwargs)
            self.switch(2, [self.editor])
            return result

        with patch.object(subprocess, "run", side_effect=switch_during_run):
            self.sync()
        self.assertEqual(self.registered(self.browser, self.editor), {self.editor})

    def test_undo_during_pruning_protects_reactivated_generation(self):
        self.switch(1, [self.browser])
        self.sync()
        self.switch(2, [self.editor])
        unlink = Path.unlink

        def undo(link):
            unlink(link)
            if (self.home / "default").readlink() == Path("default-2"):
                unlink(self.home / "default")
                (self.home / "default").symlink_to("default-1")

        with patch.object(Path, "unlink", undo):
            self.sync()
        self.assertEqual(self.registered(self.browser, self.editor), {self.browser})

    def test_no_pruning_on_missing_generation_or_redirected_state(self):
        self.switch(1, [self.browser])
        self.sync()
        self.switch(2, [self.editor])
        (self.home / "default-2.json").unlink()
        with self.assertRaises(FileNotFoundError):
            self.sync()
        self.assertEqual(self.registered(self.browser), {self.browser})
        self.roots = self.home / "redirect"
        self.roots.symlink_to(self.home)
        with self.assertRaises(ValueError):
            self.sync()
