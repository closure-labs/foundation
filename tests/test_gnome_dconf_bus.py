"""Exercise GNOME's optional live dconf bus address with UNIX sockets."""

import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest
from urllib.parse import quote


SCRIPT = Path(__file__).resolve().parents[1] / "modules/hosts/desktops/gnome/_dconf-session.sh"


class GnomeDconfBusTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix="foundation dconf,%;é=")
        self.addCleanup(directory.cleanup)
        self.runtime = Path(directory.name)
        self.probe = self.runtime / "fixture-dbus-send"
        self.probe.write_text('''#!/usr/bin/env bash
printf '%s\\n' "$@" >"$XDG_RUNTIME_DIR/probe-args"
sleep "${FIXTURE_PROBE_DELAY:-0}"
exit "${FIXTURE_PROBE_STATUS:-0}"
''')
        self.probe.chmod(0o700)

    def run_hook(self, **overrides):
        env = os.environ.copy()
        env.pop("DRY_RUN", None)
        env.pop("DBUS_SESSION_BUS_ADDRESS", None)
        env.update(XDG_RUNTIME_DIR=str(self.runtime), **overrides)
        result = subprocess.run(
            ["bash", "-eu", "-c", 'source "$1"; foundation_use_dconf_bus timeout "$2"; '
             'printf "%s" "${DBUS_SESSION_BUS_ADDRESS-unset}"', "fixture", str(SCRIPT), str(self.probe)],
            capture_output=True, text=True, env=env, check=True, timeout=3,
        )
        return result.stdout

    def test_user_socket_is_used_and_its_path_is_escaped(self):
        path = self.runtime / "bus"
        with socket.socket(socket.AF_UNIX) as connection:
            connection.bind(str(path))
            expected = "unix:path=" + quote(str(path), safe="/")
            self.assertEqual(self.run_hook(), expected)
            self.assertEqual(self.run_hook(DBUS_SESSION_BUS_ADDRESS=""), expected)
            args = (self.runtime / "probe-args").read_text().splitlines()
            self.assertIn("--bus=" + expected, args)
            self.assertIn("--reply-timeout=250", args)
            self.assertIn("org.freedesktop.DBus.GetId", args)

    def test_explicit_nonempty_address_and_dry_run_are_untouched(self):
        with socket.socket(socket.AF_UNIX) as connection:
            connection.bind(str(self.runtime / "bus"))
            self.assertEqual(self.run_hook(DBUS_SESSION_BUS_ADDRESS="unix:path=/chosen/bus"), "unix:path=/chosen/bus")
            self.assertEqual(self.run_hook(DRY_RUN="1"), "unset")
            self.assertFalse((self.runtime / "probe-args").exists())

    def test_missing_and_nonsocket_paths_keep_home_managers_fallback(self):
        self.assertEqual(self.run_hook(), "unset")
        self.assertEqual(self.run_hook(DBUS_SESSION_BUS_ADDRESS=""), "unset")
        (self.runtime / "bus").touch()
        self.assertEqual(self.run_hook(), "unset")
        self.assertFalse((self.runtime / "probe-args").exists())

    def test_failed_and_stalled_probes_keep_home_managers_fallback(self):
        with socket.socket(socket.AF_UNIX) as connection:
            connection.bind(str(self.runtime / "bus"))
            self.assertEqual(self.run_hook(FIXTURE_PROBE_STATUS="1"), "unset")
            self.assertEqual(self.run_hook(FIXTURE_PROBE_DELAY="5"), "unset")


if __name__ == "__main__":
    unittest.main()
