import configparser
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

CAMERA = Path(__file__).resolve().parents[1] / 'modules/hosts/camera/ipu7'
SPEC = importlib.util.spec_from_file_location('ipu_browsers', CAMERA / '_browsers.py')
browsers = importlib.util.module_from_spec(SPEC)
sys.dont_write_bytecode = True
SPEC.loader.exec_module(browsers)

PREF = 'user_pref("media.webrtc.camera.allow-pipewire", true);'
FLAG = 'enable-webrtc-pipewire-camera@1'


def write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(contents)
    return path


class BrowserDefaults(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / 'home'
        self.home.mkdir()
        self.config = self.home / '.config'
        self.fx = self.config / 'mozilla/firefox'
        self.chrome = self.config / 'google-chrome/Local State'
        self.drivers = Path(tmp.name) / 'drivers'
        self.device = self.drivers / 'intel-ipu7/0000:00:05.0'
        self.device.mkdir(parents=True)

    def configure(self, firefox=False, chrome=False, flatpaks=()):
        return browsers.configure(self.home, self.config, firefox=firefox, chrome=chrome, drivers=self.drivers,
                                  flatpaks=flatpaks)

    def test_no_controller_or_unselected_apps_create_nothing(self):
        self.assertEqual(self.configure(), set())
        self.assertEqual(list(self.home.iterdir()), [])
        self.device.rmdir()
        self.assertEqual(self.configure(True, True), set())
        self.assertEqual(list(self.home.iterdir()), [])
        write(self.chrome, '{}')
        self.configure(True, True)
        self.assertEqual(self.chrome.read_text(), '{}')

    def test_first_launch_and_repeat_activation(self):
        self.configure(firefox=True)
        self.assertFalse(self.chrome.exists())
        ini = self.fx / 'profiles.ini'
        profiles = configparser.ConfigParser()
        profiles.read(ini)
        profile = profiles['Profile0']
        self.assertEqual(profile['IsRelative'], '1')
        prefs = self.fx / profile['Path'] / 'prefs.js'
        self.assertTrue(prefs.resolve().is_relative_to(self.fx))
        self.assertIn(PREF, prefs.read_text())
        self.configure(chrome=True)
        flags = json.loads(self.chrome.read_text())['browser']['enabled_labs_experiments']
        self.assertEqual(flags, [FLAG])

        def snapshot():
            return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in self.home.rglob('*') if p.is_file()}

        before = snapshot()
        self.assertEqual(self.configure(True, True), set())
        self.assertEqual(snapshot(), before)

    def test_flatpak_first_launch_does_not_seed_native_profiles(self):
        self.configure(flatpaks={'org.mozilla.firefox', 'com.google.Chrome'})
        apps = self.home / '.var/app'
        prefs, = (apps / 'org.mozilla.firefox').rglob('prefs.js')
        self.assertIn(PREF, prefs.read_text())
        state = apps / 'com.google.Chrome/config/google-chrome/Local State'
        self.assertIn(FLAG, state.read_text())
        self.assertFalse(self.config.exists())

    def test_existing_firefox_registry_is_never_replaced(self):
        ini = write(self.fx / 'profiles.ini', '[Profile0]\nIsRelative=0\nPath=/unmanaged\n')
        original = ini.read_text()
        self.configure(firefox=True)
        self.assertEqual(ini.read_text(), original)
        self.assertEqual(list(self.fx.iterdir()), [ini])

    def test_new_registered_profile_is_seeded_without_following_external_paths(self):
        ini = write(self.fx / 'profiles.ini',
                    '[Profile0]\nIsRelative=1\nPath=Profiles/First Launch\n'
                    '[Profile1]\nIsRelative=1\nPath=../unrelated\n'
                    '[Profile2]\nIsRelative=1\nPath=link\n')
        profile = self.fx / 'Profiles/First Launch'
        profile.mkdir(parents=True)
        unrelated = self.fx.parent / 'unrelated'
        unrelated.mkdir()
        (self.fx / 'link').symlink_to(unrelated)
        before = ini.read_bytes()
        self.configure(firefox=True)
        self.assertEqual(ini.read_bytes(), before)
        self.assertIn(PREF, (profile / 'prefs.js').read_text())
        self.assertEqual(list(unrelated.iterdir()), [])

    def test_existing_native_legacy_and_flatpak_profiles_keep_unrelated_settings(self):
        apps = self.home / '.var/app'
        roots = (self.fx, self.home / '.mozilla/firefox', apps / 'org.mozilla.firefox/config/mozilla/firefox')
        original = 'user_pref("browser.startup.page", 3);\n'
        prefs = [write(root / 'existing.Profile 1/prefs.js', original) for root in roots]
        files = [self.chrome, apps / 'com.google.Chrome/config/google-chrome/Local State']
        state = {'other': 123, 'browser': {'enabled_labs_experiments': ['other@2'], 'keep': True}}
        for path in files:
            write(path, json.dumps(state))
        self.configure()
        for path in prefs:
            self.assertIn(original, path.read_text())
            self.assertEqual(path.read_text().count(PREF), 1)
        state['browser']['enabled_labs_experiments'].insert(0, FLAG)
        for path in files:
            self.assertEqual(json.loads(path.read_text()), state)

    def test_explicit_opt_out_wins(self):
        disabled = PREF.replace('true', 'false') + '\n'
        js = write(self.fx / 'a/user.js', disabled)
        prefs = write(self.fx / 'a/prefs.js', '')
        second = write(self.fx / 'b/prefs.js', disabled)
        state = '{"browser":{"enabled_labs_experiments":["enable-webrtc-pipewire-camera@2"]}}'
        write(self.chrome, state)
        self.configure()
        self.assertEqual(js.read_text(), disabled)
        self.assertEqual(prefs.read_text(), '')
        self.assertEqual(second.read_text(), disabled)
        self.assertEqual(self.chrome.read_text(), state)

    def test_dangling_browser_locks_defer_until_close(self):
        prefs = write(self.fx / 'a/prefs.js', '')
        write(self.chrome, '{}')
        locks = (prefs.parent / 'lock', self.chrome.parent / 'SingletonLock')
        for lock in locks:
            lock.symlink_to('unresolved-host-pid')
        self.assertEqual(self.configure(), {prefs.parent, self.chrome.parent})
        self.assertFalse((prefs.parent / '.parentlock').exists())
        self.assertEqual(prefs.read_text(), '')
        self.assertEqual(self.chrome.read_text(), '{}')
        for lock in locks:
            lock.unlink()
        self.assertEqual(self.configure(), set())
        self.assertIn(PREF, prefs.read_text())
        self.assertIn(FLAG, self.chrome.read_text())

    def test_chrome_only_changes_experiments(self):
        for state in (r'{ "browser": {"id":"\u003c"}, "number":1.30 }',
                      '{"browser": { }}', '{"keep":true}', '{"browser":{"enabled_labs_experiments":[]}}'):
            with self.subTest(state=state):
                write(self.chrome, state)
                self.configure()
                text = self.chrome.read_text()
                self.assertEqual(json.loads(text)['browser']['enabled_labs_experiments'], [FLAG])
                if 'number' in state:
                    self.assertIn(r'"id":"\u003c"}, "number":1.30', text)

    def test_firefox_does_not_follow_a_parent_lock_symlink(self):
        prefs = write(self.fx / 'profile/prefs.js', '')
        target = self.home / 'unrelated'
        (prefs.parent / '.parentlock').symlink_to(target)
        self.configure()
        self.assertFalse(target.exists())
        self.assertEqual(prefs.read_text(), '')

    def test_malformed_state_and_symlinks_are_untouched(self):
        write(self.chrome, '{"browser":')
        self.configure(chrome=True)
        self.assertEqual(self.chrome.read_text(), '{"browser":')
        self.chrome.unlink()
        prefs = self.fx / 'a/prefs.js'
        prefs.parent.mkdir(parents=True)
        for path, value in ((prefs, ''), (self.chrome, '{}')):
            path.symlink_to(write(self.home / path.name, value))
        self.configure()
        for path, value in ((prefs, ''), (self.chrome, '{}')):
            self.assertTrue(path.is_symlink())
            self.assertEqual(path.read_text(), value)


if __name__ == '__main__':
    unittest.main()
