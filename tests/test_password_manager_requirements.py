"""Verify the activation boundary without invoking sudo or changing host state."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import stat
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, call, patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("requirements", ROOT / "scripts/password_manager_requirements.py")
requirements = importlib.util.module_from_spec(spec)
spec.loader.exec_module(requirements)


class HostRequirements(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.generation = Path(self.temp.name)
        self.value = {
            "schema": 1, "manager": "1password", "package": "/nix/store/" + "a" * 32 + "-1password",
            "helper": "/nix/store/" + "b" * 32 + "-1password/share/1password/1Password-BrowserSupport",
            "helperSha256": hashlib.sha256(b"helper").hexdigest(),
            "wrapper": "/nix/store/" + "c" * 32 + "-wrapper/bin/1Password-BrowserSupport",
            "wrapperSha256": hashlib.sha256(b"wrapper").hexdigest(),
            "hostPath": "/var/lib/finite/password-managers/1password/" + "c" * 32 + "-wrapper/1Password-BrowserSupport",
        }
        self.overrides = {}
        self.missing = set()
        self.alias = Path(self.value['package']) / 'share'
        self.alias_target = Path(self.value['helper']).parents[1]
        self.contents = {self.value['helper']: b'helper', self.value['wrapper']: b'wrapper', self.value['hostPath']: b'wrapper'}

    def write(self):
        (self.generation / "foundation-password-managers.json").write_text(json.dumps(self.value))

    @contextlib.contextmanager
    def installed(self, gid=1001):
        original_read = Path.read_bytes
        original_link = Path.readlink
        def contents(path):
            return self.contents[str(path)] if str(path) in self.contents else original_read(path)
        def info(path):
            name = str(path)
            if name in self.missing:
                raise FileNotFoundError(name)
            if path == self.alias:
                mode = stat.S_IFLNK | 0o777
            elif name in (self.value['helper'], self.value['wrapper']):
                mode = stat.S_IFREG | 0o555
            elif name == self.value['hostPath']:
                mode = stat.S_IFREG | 0o2755
            else:
                mode = stat.S_IFDIR | 0o755
            values = {'st_mode': mode, 'st_uid': 0, 'st_gid': gid}
            values.update(self.overrides.get(name, {}))
            return SimpleNamespace(**values)
        def link(path):
            return self.alias_target if path == self.alias else original_link(path)
        with patch.object(requirements.grp, 'getgrnam', return_value=Mock(gr_gid=gid)), \
             patch.object(requirements.os, 'statvfs', return_value=SimpleNamespace(f_flag=0)), \
             patch.object(Path, 'lstat', info), patch.object(Path, 'read_bytes', contents), \
             patch.object(Path, 'readlink', link):
            yield

    def test_absent_manager_has_no_host_requirement(self):
        requirements.check_host_requirements(self.generation)

    def test_invalid_requirement_is_rejected(self):
        for key, value in [("schema", True), ("manager", "other"), ("package", "/tmp/package"),
                           ("helperSha256", "wrong"), ("wrapper", "/bin/sh"),
                           ("hostPath", "/tmp/1Password-BrowserSupport")]:
            with self.subTest(key=key):
                original = self.value[key]
                self.value[key] = value
                self.write()
                with self.assertRaises(ValueError):
                    requirements.check_host_requirements(self.generation)
                self.value[key] = original

    def test_unattended_activation_never_elevates_or_skips_an_unmet_requirement(self):
        self.write()
        with patch.object(requirements.sys, "stdin", io.StringIO("y\n")), \
             patch.object(requirements.subprocess, "run") as run, \
             patch.object(requirements.grp, "getgrnam", side_effect=KeyError("onepassword")):
            selected = requirements.select_browser_helper(self.generation)
            self.assertEqual(selected, self.generation)
            with self.assertRaisesRegex(ValueError, "foundation.passwordManagers.onePassword.enable = false"):
                requirements.check_host_requirements(selected)
            run.assert_not_called()

    def test_no_gui_package_or_existing_helper_skips_prompt_and_sudo(self):
        with patch.object(requirements, "_confirm") as prompt, patch.object(requirements.subprocess, "run") as run:
            self.assertEqual(requirements.select_browser_helper(self.generation), self.generation)
            self.write()
            with patch.object(Path, "exists", return_value=True):
                self.assertEqual(requirements.select_browser_helper(self.generation), self.generation)
            prompt.assert_not_called()
            run.assert_not_called()

    def test_only_matching_root_owned_setgid_helper_satisfies_requirement(self):
        self.write()
        with self.installed():
            requirements.check_host_requirements(self.generation)
            self.contents[self.value['hostPath']] = b'changed'
            with self.assertRaisesRegex(ValueError, "content differs"):
                requirements.check_host_requirements(self.generation)

    def test_existing_helper_rejects_an_incompatible_mount(self):
        self.write()
        for flag in (requirements.os.ST_NOSUID, requirements.os.ST_NOEXEC):
            with self.subTest(flag=flag), self.installed(), \
                 patch.object(requirements.os, 'statvfs', return_value=SimpleNamespace(f_flag=flag)), \
                 self.assertRaisesRegex(ValueError, 'supports setgid'):
                requirements.check_host_requirements(self.generation)

    def test_identity_group_requires_gid_larger_than_1000(self):
        self.write()
        for gid in (0, 946, 1000):
            with self.subTest(gid=gid), self.installed(gid=gid), \
                 self.assertRaisesRegex(ValueError, 'GID must be larger than 1000'):
                requirements.check_host_requirements(self.generation)
        with self.installed(gid=1001):
            requirements.check_host_requirements(self.generation)

    def test_missing_source_closure_is_rejected(self):
        self.write()
        for name in ('package', 'helper', 'wrapper'):
            with self.subTest(name=name), self.installed():
                self.missing.add(self.value[name])
                with self.assertRaises(ValueError):
                    requirements.check_host_requirements(self.generation)
                self.missing.clear()

    def test_source_hashes_must_match(self):
        self.write()
        for name in ('helper', 'wrapper'):
            with self.subTest(name=name), self.installed():
                original = self.contents[self.value[name]]
                self.contents[self.value[name]] = b'changed'
                with self.assertRaisesRegex(ValueError, 'source content differs'):
                    requirements.check_host_requirements(self.generation)
                self.contents[self.value[name]] = original

    def test_source_and_destination_ancestors_are_not_writable_symlinks_or_user_owned(self):
        self.write()
        for parent in (Path(self.value['hostPath']).parent, Path(self.value['helper']).parent,
                       Path(self.value['wrapper']).parent):
            for change in ({'st_uid': 1000}, {'st_mode': stat.S_IFDIR | 0o775},
                           {'st_mode': stat.S_IFDIR | 0o757}, {'st_mode': stat.S_IFLNK | 0o777}):
                with self.subTest(parent=str(parent), change=change), self.installed():
                    self.overrides[str(parent)] = change
                    with self.assertRaises(ValueError):
                        requirements.check_host_requirements(self.generation)
                    self.overrides.clear()

    def test_standard_sticky_store_is_allowed_but_not_writable_outputs(self):
        self.write()
        with self.installed():
            self.overrides['/nix/store'] = {'st_mode': stat.S_IFDIR | 0o1775}
            requirements.check_host_requirements(self.generation)
            self.overrides['/nix/store'] = {'st_mode': stat.S_IFDIR | 0o775}
            with self.assertRaises(ValueError):
                requirements.check_host_requirements(self.generation)
            self.overrides['/nix/store'] = {'st_mode': stat.S_IFDIR | 0o1775}
            self.overrides[self.value['package']] = {'st_mode': stat.S_IFDIR | 0o1775}
            with self.assertRaises(ValueError):
                requirements.check_host_requirements(self.generation)

    def test_destination_owner_group_mode_and_type(self):
        self.write()
        for change in ({'st_uid': 1000}, {'st_gid': 201}, {'st_mode': stat.S_IFREG | 0o755},
                       {'st_mode': stat.S_IFREG | 0o6755}, {'st_mode': stat.S_IFREG | 0o2775},
                       {'st_mode': stat.S_IFLNK | 0o777}):
            with self.subTest(change=change), self.installed():
                self.overrides[self.value['hostPath']] = change
                with self.assertRaises(ValueError):
                    requirements.check_host_requirements(self.generation)
                self.overrides.clear()

    def test_package_alias_cannot_escape_store_or_change_helper(self):
        self.write()
        for target in (Path('/tmp/redirect'), Path('/nix/store/' + 'd' * 32 + '-other/share')):
            with self.subTest(target=str(target)), self.installed():
                self.alias_target = target
                with self.assertRaises(ValueError):
                    requirements.check_host_requirements(self.generation)

    def test_review_uses_only_the_packaged_installer_and_literal_arguments(self):
        bundle = Path("/nix/store/" + "d" * 32 + "-foundation-helper-source/scripts/password-manager-setup")
        request = Path("/nix/store/" + "e" * 32 + "-foundation-password-managers.json")
        with patch.object(requirements, "INSTALLER", bundle), patch.object(requirements, "_trusted"), \
             patch.object(Path, "resolve", return_value=request), \
             patch.object(requirements.subprocess, "run", return_value=Mock(stdout=json.dumps(self.value))) as run:
            command = requirements._review(self.generation, self.value)
            run.assert_called_once_with(["/usr/bin/python3", "-I", str(bundle), "inspect",
                                         "--requirement", str(request)], check=True, text=True,
                                        stdout=requirements.subprocess.PIPE)
            self.assertEqual(command, ["/usr/bin/sudo", "--", "/usr/bin/python3", "-I", str(bundle),
                "install", "--requirement", str(request), "--approve-package", self.value["package"],
                "--approve-helper-sha256", self.value["helperSha256"],
                "--approve-wrapper-sha256", self.value["wrapperSha256"]])
            run.return_value.stdout = "{}"
            with self.assertRaisesRegex(ValueError, "changed"):
                requirements._review(self.generation, self.value)

    def test_user_writable_installer_and_requirement_rejected_before_review(self):
        with patch.object(requirements.subprocess, "run") as run:
            with patch.object(requirements, "INSTALLER", self.generation / "password-manager-setup"), \
                    self.assertRaisesRegex(ValueError, "immutable"):
                requirements._review(self.generation, self.value)
            bundle = Path("/nix/store/" + "d" * 32 + "-foundation-helper-source/scripts/password-manager-setup")
            self.write()
            with patch.object(requirements, "INSTALLER", bundle), patch.object(requirements, "_trusted"), \
                    self.assertRaisesRegex(ValueError, "immutable"):
                requirements._review(self.generation, self.value)
            run.assert_not_called()

    @contextlib.contextmanager
    def choice(self, response, *, graphical=False):
        self.write()
        command = ["/usr/bin/sudo", "--", "/usr/bin/python3", "-I", "/nix/store/fixture", "install"]
        stdin, stderr = io.StringIO(response), io.StringIO()
        stdin.isatty = stderr.isatty = lambda: not graphical
        with patch.object(requirements, "_immutable"), patch.object(requirements.sys, "stdin", stdin), \
             patch.object(requirements.sys, "stderr", stderr), \
             patch.object(requirements, "_review", return_value=command), \
             patch.object(requirements.subprocess, "run") as run, \
             patch.object(requirements, "check_host_requirements") as verify, \
             patch.dict(requirements.os.environ, FOUNDATION_CONFIGURE_DIALOG="1", WAYLAND_DISPLAY="wayland-0",
                        FOUNDATION_DIALOG_ZENITY="/pinned/zenity", FOUNDATION_DIALOG_TERMINAL="/pinned/foot"):
            yield command, run, verify, stderr

    def variant(self):
        variant = self.generation / "standalone"
        variant.mkdir()
        (variant / "activate").touch()
        link = self.generation / "specialisation" / requirements.WITHOUT_BROWSER
        link.parent.mkdir()
        link.symlink_to(variant)
        return variant

    def test_yes_shows_purpose_then_elevates_once_and_verifies(self):
        with self.choice("maybe\ny\n") as (command, run, verify, output):
            def execute(*args, **kwargs):
                self.assertIn("Yes requires sudo", output.getvalue())
                self.assertIn("browser extensions", output.getvalue())
            run.side_effect = execute
            self.assertEqual(requirements.select_browser_helper(self.generation), self.generation)
            run.assert_called_once_with(command, check=True, cwd="/")
            verify.assert_called_once_with(self.generation)

    def test_no_or_default_selects_only_the_standalone_generation(self):
        variant = self.variant()
        for answer in ("N\n", "no\n", "\n"):
            with self.choice(answer) as (_, run, verify, output):
                self.assertEqual(requirements.select_browser_helper(self.generation), variant)
                run.assert_not_called()
                verify.assert_not_called()
        (variant / "foundation-password-managers.json").write_text(json.dumps(self.value))
        with self.choice("n\n"), self.assertRaisesRegex(ValueError, "Invalid standalone"):
            requirements.select_browser_helper(self.generation)

    def test_eof_failed_sudo_or_failed_recheck_cannot_activate(self):
        with self.choice("") as (_, run, _, _), self.assertRaisesRegex(ValueError, "cancelled"):
            requirements.select_browser_helper(self.generation)
        run.assert_not_called()
        with self.choice("Y\n") as (command, run, verify, _):
            run.side_effect = requirements.subprocess.CalledProcessError(1, command)
            with self.assertRaises(requirements.subprocess.CalledProcessError):
                requirements.select_browser_helper(self.generation)
            verify.assert_not_called()
        with self.choice("yes\n") as (_, _, verify, _):
            verify.side_effect = ValueError("mismatch")
            with self.assertRaisesRegex(ValueError, "mismatch"):
                requirements.select_browser_helper(self.generation)

    def test_explicit_graphical_apply_lets_sudo_handle_authentication(self):
        variant = self.variant()
        for code in (0, 1, 2):
            with self.choice("", graphical=True) as (command, run, verify, _):
                run.return_value.returncode = code
                if code == 2:
                    with self.assertRaisesRegex(ValueError, "Unable to confirm"):
                        requirements.select_browser_helper(self.generation, configure=True)
                else:
                    selected = requirements.select_browser_helper(self.generation, configure=True)
                    self.assertEqual(selected, variant if code else self.generation)
                prompt = run.call_args_list[0].args[0]
                self.assertEqual(prompt[0], "/pinned/zenity")
                self.assertIn("--default-cancel", prompt)
                self.assertIn("Yes requires sudo", " ".join(prompt))
                if code:
                    self.assertEqual(run.call_count, 1)
                    verify.assert_not_called()
                else:
                    self.assertEqual(run.call_args_list[1], call(
                        ["/pinned/foot", "--config=/dev/null", "--title=1Password browser helper — sudo",
                         "--", *command], check=True, cwd="/"))
                    verify.assert_called_once()

    def test_duplicate_fields_and_non_regular_or_oversized_requirement_are_rejected(self):
        path = self.generation / 'foundation-password-managers.json'
        path.write_text('{"schema":1,"schema":1}')
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            requirements.check_host_requirements(self.generation)
        path.write_text(' ' * 16385)
        with self.assertRaisesRegex(ValueError, 'oversized'):
            requirements.check_host_requirements(self.generation)
        path.unlink(); path.mkdir()
        with self.assertRaisesRegex(ValueError, 'regular JSON file'):
            requirements.check_host_requirements(self.generation)

    def test_failed_preflight_never_runs_generation_preparation(self):
        self.write()
        entry = self.generation / 'foundation-prepare'
        entry.write_text('#!/bin/sh\nexit 0\n'); entry.chmod(0o755)
        sys.path.insert(0, str(ROOT / 'scripts'))
        try:
            spec = importlib.util.spec_from_file_location('home_requirements_test', ROOT / 'scripts/home.py')
            home = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(home)
            with patch.object(home, 'check_host_requirements', requirements.check_host_requirements), \
                 patch.object(home, 'run') as run, patch.object(home, 'commit_stage') as commit, \
                 self.installed(gid=0):
                with self.assertRaises(ValueError):
                    home.prepare_generation(self.generation)
                run.assert_not_called()
                commit.assert_not_called()
        finally:
            sys.path.pop(0)


if __name__ == '__main__':
    unittest.main()
