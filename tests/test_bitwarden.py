"""Exercise interactive policy setup without a real polkit session or sudo."""
import hashlib
import importlib.util
import io
from pathlib import Path
import unittest
from types import SimpleNamespace
from unittest.mock import patch

SOURCE = Path(__file__).resolve().parents[1] / "modules/home/password-managers/_bitwarden.py"
SPEC = importlib.util.spec_from_file_location("bitwarden_setup", SOURCE)
bw = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bw)


class BitwardenSetup(unittest.TestCase):
    def setUp(self):
        self.source = Path("/nix/store/fixture/share/polkit-1/actions") / bw.DEST.name
        self.command = ["/usr/bin/sudo", "--", "/usr/bin/install", "fixture"]
        self.run = self.enterContext(patch.object(bw.subprocess, "run"))
        self.registered = self.enterContext(patch.object(bw, "registered", return_value=False))
        self.review = self.enterContext(patch.object(bw, "install_command", return_value=self.command))
        self.enterContext(patch.dict(bw.os.environ, {}, clear=True))
        self.enterContext(patch.object(bw.sys, "stderr", io.StringIO()))
        self.enterContext(patch.object(bw.sys, "stdin", io.StringIO()))
        bw.sys.stdin.isatty = bw.sys.stderr.isatty = lambda: True

    def test_existing_action_skips_review(self):
        self.registered.return_value = True
        bw.offer(self.source)
        self.review.assert_not_called()
        self.run.assert_not_called()

    def test_unattended_and_decline_never_elevate(self):
        for response in ("no\n", "\n", ""):
            with patch.object(bw.sys.stdin, "readline", return_value=response):
                bw.offer(self.source)
        self.review.reset_mock()
        bw.sys.stdin.isatty = lambda: False
        bw.offer(self.source)
        self.review.assert_not_called()
        self.run.assert_not_called()

    def test_approve_rechecks_then_reloads_only_when_needed(self):
        for ready in (True, False):
            self.run.reset_mock()
            self.registered.side_effect = [False, False, ready, True]
            with patch.object(bw.sys.stdin, "readline", return_value="yes\n"):
                bw.offer(self.source)
            expected = [self.command] if ready else [self.command, bw.RELOAD]
            self.assertEqual([call.args[0] for call in self.run.call_args_list], expected)

    def test_graphical_skip_does_not_launch_a_terminal(self):
        bw.sys.stdin.isatty = lambda: False
        self.run.return_value.returncode = 1
        with patch.dict(bw.os.environ, FOUNDATION_CONFIGURE_DIALOG="1", WAYLAND_DISPLAY="wayland-0",
                        FOUNDATION_DIALOG_ZENITY="zenity", FOUNDATION_DIALOG_TERMINAL="foot"):
            bw.offer(self.source)
        self.assertEqual([call.args[0][0] for call in self.run.call_args_list], ["zenity"])

    def test_changed_command_refused(self):
        self.review.side_effect = [self.command, ["different"]]
        with patch.object(bw.sys.stdin, "readline", return_value="y\n"), self.assertRaises(ValueError):
            bw.offer(self.source)
        self.run.assert_not_called()


class PolicyValidation(unittest.TestCase):
    def test_reject_non_store_policy(self):
        with self.assertRaises(ValueError):
            bw.install_command(SOURCE)

    def test_only_reviewed_bytes_can_be_installed(self):
        source = Path("/nix/store/fixture") / bw.DEST.name
        meta = SimpleNamespace(st_mode=0o100444, st_uid=0, st_size=6)
        with patch.object(Path, "resolve", lambda p, **kwargs: p), \
                patch.object(Path, "stat", return_value=meta), \
                patch.object(Path, "read_bytes", return_value=b"policy"), \
                patch.object(Path, "is_symlink", return_value=False), \
                patch.object(Path, "exists", return_value=False):
            with self.assertRaisesRegex(ValueError, "untrusted"):
                bw.install_command(source)
            with patch.object(bw, "DIGEST", hashlib.sha256(b"policy").hexdigest()):
                command = bw.install_command(source)
                self.assertEqual(command[-2:], [str(source), str(bw.DEST)])
                with patch.object(Path, "is_symlink", return_value=True):
                    with self.assertRaisesRegex(ValueError, "overwrite"):
                        bw.install_command(source)
