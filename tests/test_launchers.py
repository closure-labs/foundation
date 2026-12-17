"""Exercise launcher repair on a merged profile without modifying its packages."""
import configparser
import gzip
import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "modules/providers/graphics/_launchers.py"
DESKTOP = "org.example.Painter.desktop"


class Launchers(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.profile = self.root / "profile"
        self.apps = self.profile / "share/applications"
        self.package = self.root / "wrapped"
        self.binary = self.package / "bin/paint"
        self.catalog = self.root / "appstream"
        data = self.catalog / "share/app-info"
        self.icon = data / "icons/nixos/128x128/painter.png"
        for directory in (self.apps, self.profile / "bin", self.binary.parent,
                          self.package / "share/applications", data / "xmls", self.icon.parent):
            directory.mkdir(parents=True)
        self.binary.write_text("#!/bin/sh\nexit 0\n")
        self.binary.chmod(0o755)
        (self.profile / "bin/paint").symlink_to(self.binary)
        self.icon.write_bytes(b"cached icon")
        with gzip.open(data / "xmls/nixos_x86_64_linux.xml.gz", "wt") as stream:
            stream.write(f"""<components origin="nixos-unstable">
              <component type="desktop-application">
                <id>org.example.Painter</id>
                <name xml:lang="de">Maler</name><name>Painter</name>
                <pkgname>paint-suite</pkgname>
                <launchable type="desktop-id">{DESKTOP}</launchable>
                <icon type="cached" width="128" height="128">painter.png</icon>
              </component>
            </components>""")

    def repair(self, attribute="paint-suite", required=True, label=None, main="paint"):
        manifest = self.root / "manifest.json"
        manifest.write_text(json.dumps({"drawing": {
            "package": str(self.package), "attribute": attribute, "main": main,
            "label": label, "required": required,
        }}))
        subprocess.run([sys.executable, SCRIPT, self.profile, self.catalog, manifest], check=True)

    def entry(self, filename, fields):
        source = self.package / "share/applications" / filename
        source.write_text(f"[Desktop Entry]\nType=Application\nExec={self.binary} %U\n{fields}")
        (self.apps / filename).symlink_to(source)
        return source

    def read_entry(self):
        desktop = configparser.ConfigParser(interpolation=None)
        desktop.optionxform = str
        desktop.read(self.apps / DESKTOP)
        return desktop["Desktop Entry"]

    def test_valid_suite_and_hidden_handler_survive_stale_catalog_id(self):
        entries = {}
        for name in ("sketch", "paint"):
            source = self.entry(f"{name}.desktop", f"Name={name}\nIcon={self.icon}\n")
            entries[source.name] = source.read_bytes()
        handler = self.entry("handler.desktop", "Name=Handler\nNoDisplay=true\n")
        entries[handler.name] = handler.read_bytes()
        self.repair()
        self.assertEqual({p.name: p.read_bytes() for p in self.apps.iterdir()}, entries)
        self.assertTrue(all((self.apps / name).is_symlink() for name in entries))

    def test_repairs_only_missing_name_and_broken_icon_in_primary_group(self):
        action = "[Desktop Action New]\nName=New\nIcon=document-new\nExec=paint --new\n"
        source = self.entry(DESKTOP, f"Name[de]=Maler\nIcon=/missing/icon.svg\nActions=New;\n\n{action}")
        original = source.read_bytes()
        self.repair()
        self.assertEqual(source.read_bytes(), original)
        self.assertEqual(list(self.apps.iterdir()), [self.apps / DESKTOP])
        entry = self.read_entry()
        self.assertEqual(entry["Name"], "Painter")
        self.assertEqual(entry["Name[de]"], "Maler")
        self.assertEqual(entry["Exec"], f"{self.binary} %U")
        self.assertEqual(entry["Icon"], str(self.icon))
        self.assertEqual(entry["Actions"], "New;")
        self.assertIn(action, (self.apps / DESKTOP).read_text())

    def test_missing_icon_does_not_replace_a_valid_name(self):
        source = self.entry(DESKTOP, "Name=Painter Pro\n")
        original = source.read_bytes()
        # buildEnv can link an entire directory when the package is its only contributor.
        (self.apps / DESKTOP).unlink()
        self.apps.rmdir()
        self.apps.symlink_to(source.parent)
        self.repair()
        self.assertEqual(source.read_bytes(), original)
        entry = self.read_entry()
        self.assertEqual(entry["Name"], "Painter Pro")
        self.assertEqual(entry["Icon"], str(self.icon))

    def test_missing_launcher_uses_default_name_cached_icon_and_wrapped_program(self):
        self.repair(required=False)
        entry = self.read_entry()
        self.assertEqual(entry["Type"], "Application")
        self.assertEqual(entry["Name"], "Painter")
        self.assertEqual(entry["Icon"], str(self.icon))
        self.assertEqual(shlex.split(entry["Exec"]), [str(self.binary)])
        self.assertFalse((self.package / "share/applications" / DESKTOP).exists())

    def test_cli_without_catalog_entry_is_ignored(self):
        self.repair(attribute="paint-cli", required=False)
        self.assertEqual(list(self.apps.iterdir()), [])

    def test_other_packages_override_keeps_its_id(self):
        override = self.root / "custom.desktop"
        override.write_text("[Desktop Entry]\nType=Application\nName=Custom\nExec=/bin/true\n")
        original = override.read_bytes()
        (self.apps / DESKTOP).symlink_to(override)
        self.repair()
        self.assertEqual(list(self.apps.iterdir()), [self.apps / DESKTOP])
        self.assertEqual((self.apps / DESKTOP).readlink(), override)
        self.assertEqual(override.read_bytes(), original)

    def test_installed_theme_icon_and_valid_entry_need_no_catalog(self):
        icon = self.profile / "share/icons/hicolor/scalable/apps/paint.svg"
        icon.parent.mkdir(parents=True)
        icon.touch()
        source = self.entry(DESKTOP, "Name=Paint Studio\nIcon=paint\n")
        self.catalog.rename(self.root / "unused")
        self.repair()
        self.assertTrue((self.apps / DESKTOP).samefile(source))

    def test_hidden_handler_is_preserved_alongside_visible_gnome_fallback(self):
        handler = self.entry(DESKTOP, "Name=Handler\nNoDisplay=true\n")
        self.entry("settings.desktop", "OnlyShowIn=KDE;\nName=Settings\n")
        self.repair()
        self.assertTrue((self.apps / DESKTOP).samefile(handler))
        visible = self.apps / "drawing-gnome.desktop"
        self.assertIn("OnlyShowIn=GNOME;", visible.read_text())
        self.assertIn("Name=Painter", visible.read_text())
        self.assertIn(f"Exec={self.binary}", visible.read_text())

    def test_repairs_a_machine_name_and_stale_commands_under_the_same_id(self):
        source = self.entry(DESKTOP, f"Name=org.example.Painter\nTryExec=gone\nIcon={self.icon}\n")
        source.write_text(source.read_text().replace(str(self.binary), "gone"))
        self.repair(label="Paint Studio")
        entry = self.read_entry()
        self.assertEqual(entry["Name"], "Paint Studio")
        self.assertEqual(entry["TryExec"], str(self.binary))
        self.assertEqual(shlex.split(entry["Exec"]), [str(self.binary), "%U"])
        self.assertEqual(list(self.apps.iterdir()), [self.apps / DESKTOP])

    def test_uncatalogued_graphical_app_gets_its_label_and_packaged_icon(self):
        pixmaps = self.profile / "share/pixmaps"
        pixmaps.mkdir()
        (pixmaps / "paint.png").touch()
        self.repair(attribute="paint-studio", label="Paint Studio")
        entry = (self.apps / "drawing.desktop").read_text()
        self.assertIn("Name=Paint Studio", entry)
        self.assertIn("Icon=paint", entry)
        self.assertIn(f"Exec={self.binary}", entry)

    def test_does_not_guess_between_unrelated_software_center_binaries(self):
        (self.package / "bin/convert").symlink_to(self.binary)
        self.repair(required=False, main=None)
        self.assertEqual(list(self.apps.iterdir()), [])

    def test_one_malformed_entry_does_not_break_the_profile(self):
        bad = self.entry("broken.desktop", "")
        bad.write_text("bad header")
        source = self.entry(DESKTOP, f"Name=Painter\nIcon={self.icon}\n")
        source.write_text(source.read_text().replace(str(self.binary), '"unclosed'))
        self.repair()
        self.assertEqual(self.read_entry()["Exec"], str(self.binary))
        self.assertTrue((self.apps / bad.name).samefile(bad))

    def test_browser_alias_is_hidden_only_when_it_duplicates_the_main_entry(self):
        fields = f"Name=Google Chrome\nIcon={self.icon}\n"
        legacy = self.entry("google-chrome.desktop", fields)
        current = self.entry("com.google.Chrome.desktop", fields)
        self.repair(attribute="google-chrome")
        self.assertTrue((self.apps / current.name).samefile(current))
        self.assertIn("NoDisplay=true", (self.apps / legacy.name).read_text())
        self.assertNotIn("NoDisplay", legacy.read_text())
        self.assertEqual(len(list(self.apps.iterdir())), 2)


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

    def switch(self, generation, names):
        profile = self.data / generation
        directory = profile / "share/applications"
        directory.mkdir(parents=True)
        for name in names:
            (directory / name).write_text(generation)
        self.alias.unlink(missing_ok=True)
        self.alias.symlink_to(profile)
        self.refresh()

    def refresh(self, desktop="gnome"):
        subprocess.run([sys.executable, SCRIPT.with_name("_refresh-launchers.py"),
                        self.data, desktop], check=True)

    def test_install_upgrade_remove_and_leave_gnome(self):
        self.switch("first", ["Firefox Nix.desktop", "old.desktop", "mimeinfo.cache"])
        browser = self.apps / "Firefox Nix.desktop"
        self.assertEqual(browser.read_text(), "first")
        self.assertFalse((self.apps / "mimeinfo.cache").exists())
        self.switch("second", ["Firefox Nix.desktop", "custom.desktop"])
        self.refresh()
        self.assertEqual(browser.read_text(), "second")
        self.assertEqual((self.apps / "custom.desktop").read_text(), "second")
        self.assertFalse((self.apps / "old.desktop").is_symlink())
        self.alias.unlink()
        self.refresh("kde")
        self.assertEqual(list(self.apps.iterdir()), [])

    def test_preserve_local_overrides_and_unrelated_links(self):
        self.apps.mkdir()
        local = self.apps / "custom.desktop"
        local.write_text("Hidden=true")
        broken = self.apps / "missing.desktop"
        broken.symlink_to(self.data / "missing")
        self.switch("first", [local.name, broken.name, "replace.desktop"])
        replacement = self.apps / "replace.desktop"
        replacement.unlink()
        replacement.write_text("personal")
        self.switch("empty", [])
        self.assertEqual(local.read_text(), "Hidden=true")
        self.assertEqual(replacement.read_text(), "personal")
        self.assertEqual(broken.readlink(), self.data / "missing")
