import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


SOURCE = Path(__file__).resolve().parents[1] / "modules/home/shell/_login-shell.py"
spec = importlib.util.spec_from_file_location("login_shell", SOURCE)
shell = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shell)


class LoginShell(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        root = Path(directory.name)
        self.chsh, self.bash, self.fish = (root / name for name in ("chsh", "bash", "fish"))
        for path in (self.chsh, self.bash, self.fish):
            path.touch(mode=0o755)
        approved = root / "shells"
        approved.write_text(f"# {root}/zsh\n{self.bash}\n{self.fish} # system Fish\n{root}/missing\n")
        self.enterContext(patch.object(shell, "SHELLS", approved))
        self.enterContext(patch.object(shell, "CHSH", (self.chsh,)))
        self.account = SimpleNamespace(pw_name="alice", pw_shell=str(self.bash))
        self.enterContext(patch.object(shell.pwd, "getpwuid", return_value=self.account))
        self.uid = self.enterContext(patch.object(shell.os, "getuid", return_value=1000))
        self.enterContext(patch.object(shell.os, "geteuid", return_value=1000))
        self.run = self.enterContext(patch.object(shell.subprocess, "run"))

    def test_preflight_and_current_shell_do_not_call_chsh(self):
        shell.select_shell("alice", "fish", check=True)
        shell.select_shell("alice", "bash")
        self.run.assert_not_called()

    def test_change_only_the_callers_shell(self):
        shell.select_shell("alice", "fish")
        self.run.assert_called_once_with([self.chsh, "-s", self.fish], check=True)

    def test_require_host_approval_and_executable(self):
        self.fish.chmod(0o644)
        for name in ("zsh", "missing", "fish", "../bash", "bash;true"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "/etc/shells"):
                shell.select_shell("alice", name)
        self.run.assert_not_called()

    def test_never_change_a_different_or_privileged_account(self):
        with self.assertRaises(ValueError):
            shell.select_shell("bob", "fish")
        self.uid.return_value = 0
        with self.assertRaises(ValueError):
            shell.select_shell("alice", "fish")
        self.run.assert_not_called()

    def test_missing_tool_and_refused_changes_are_errors(self):
        self.run.side_effect = subprocess.CalledProcessError(1, "chsh")
        with self.assertRaises(subprocess.CalledProcessError):
            shell.select_shell("alice", "fish")
        self.chsh.unlink()
        with self.assertRaisesRegex(ValueError, "chsh"):
            shell.select_shell("alice", "fish", check=True)
