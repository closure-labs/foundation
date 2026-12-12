"""Exercise the Chromium launch path without opening a browser or using a personal profile."""

from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


LAUNCHER = Path(__file__).resolve().parents[1] / "modules/hosts/camera/ipu7/_chromium-camera.sh"
FEATURE = "WebRtcPipeWireCamera"


class ChromiumCameraTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.browser = Path(temp.name) / "chromium"
        self.browser.write_text('#!/bin/sh\nfor arg do printf "%s\\0" "$arg"; done\n')
        self.browser.chmod(0o755)

    def launch(self, detected, *arguments):
        detector = shutil.which("true" if detected else "false")
        result = subprocess.run(["bash", LAUNCHER, detector, self.browser, *arguments],
                                capture_output=True, check=True)
        return [arg.decode() for arg in result.stdout.split(b"\0")[:-1]]

    def test_other_hardware_keeps_argv_unchanged(self):
        args = ["--enable-features=WaylandWindowDecorations", "--profile-directory=Profile 1",
                "", "--", "--enable-features=Literal"]
        self.assertEqual(self.launch(False, *args), args)

    def test_ipu_enables_camera_for_arbitrary_user_data_and_named_profiles(self):
        args = ["--user-data-dir=/tmp/user data", "--profile-directory=Profile 2", "about:blank"]
        result = self.launch(True, *args)
        result.remove("--enable-features=" + FEATURE)
        self.assertEqual(result, args)

    def test_ipu_preserves_existing_features_and_end_of_options(self):
        enabled = ["WaylandWindowDecorations", "SomeFeature<Trial"]
        before = ["--enable-features=" + ",".join(enabled), "--disable-features=AnotherFeature",
                  "--profile-directory=Profile 1"]
        after = ["--", "--enable-features=literal", "a b", ""]
        result = self.launch(True, *before, *after)
        self.assertEqual(result[result.index("--"):], after)
        switches = result[:result.index("--")]
        self.assertIn("--disable-features=AnotherFeature", switches)
        self.assertIn("--profile-directory=Profile 1", switches)
        features = [s.partition("=")[2] for s in switches if s.startswith("--enable-features=")][-1]
        self.assertCountEqual(features.split(","), [*enabled, FEATURE])

    def test_ipu_does_not_duplicate_an_enabled_camera(self):
        for feature in (FEATURE, FEATURE + "<Trial", FEATURE + ":key/value"):
            with self.subTest(feature=feature):
                args = ["--enable-features=Other," + feature]
                self.assertEqual(self.launch(True, *args), args)

    def test_ipu_respects_last_enable_switch_and_explicit_disable(self):
        args = ["--enable-features=First", "--enable-features=Last"]
        self.assertEqual(self.launch(True, *args), [args[0], args[1] + "," + FEATURE])
        args.append("--disable-features=Other," + FEATURE)
        self.assertEqual(self.launch(True, *args), args)


if __name__ == "__main__":
    unittest.main()
