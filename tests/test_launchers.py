"""Check Wayland app identity and clean up only Foundation-owned GNOME links."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "modules/providers/graphics/_refresh-launchers.py"
DESKTOP = "org.example.Painter.desktop"


class WaylandIdentity(unittest.TestCase):
    def test_window_ids(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / DESKTOP
            path.touch()
            for ids, success in [([], False), (["other"], False),
                                 ([path.stem, "other"], False), ([path.stem], True)]:
                with self.subTest(ids=ids):
                    trace = "".join(f' -> xdg_toplevel#53.set_app_id("{name}")\n' for name in ids)
                    result = subprocess.run(
                        [sys.executable, Path(__file__).with_name("check-wayland-id.py"), path],
                        input=trace, text=True, capture_output=True)
                    self.assertEqual(result.returncode == 0, success, result.stderr)


class SessionLaunchers(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.data = Path(temporary.name) / "user data"
        self.apps = self.data / "applications"
        self.alias = self.data / "foundation/gnome-profile"
        self.alias.parent.mkdir(parents=True)

    def refresh(self):
        subprocess.run([sys.executable, SCRIPT, self.data], check=True)

    def test_clean_up_only_foundation_links_including_broken_targets(self):
        self.apps.mkdir()
        local = self.apps / "custom.desktop"
        local.write_text("Hidden=true")
        unrelated = self.apps / "missing.desktop"
        unrelated.symlink_to(self.data / "missing")
        old = self.apps / "Firefox Nix.desktop"
        old.symlink_to(self.alias / "share/applications" / old.name)
        self.refresh()
        self.refresh()
        self.assertFalse(old.is_symlink())
        self.assertEqual(local.read_text(), "Hidden=true")
        self.assertEqual(unrelated.readlink(), self.data / "missing")

    def test_cleanup_never_creates_new_launchers(self):
        applications = self.alias / "share/applications"
        applications.mkdir(parents=True)
        (applications / DESKTOP).write_text("Launcher")
        self.refresh()
        self.assertFalse(self.apps.exists())


if __name__ == "__main__":
    unittest.main()
