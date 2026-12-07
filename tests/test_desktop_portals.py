"""Exercise desktop portal qualification against fixture busctl responses."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


PROBE = Path(__file__).with_name("desktop-portal-smoke.sh")
GNOME_BACKEND = "org.freedesktop.impl.portal.desktop.gnome"


class DesktopPortalProbeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.bin = Path(directory.name)
        self.calls = self.bin / "calls"
        busctl = self.bin / "busctl"
        busctl.write_text(
            r'''#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$*" >>"$PORTAL_CALLS"
[[ $1 == --user && $2 == --no-pager && $3 == --timeout=5s ]]
shift 3
case "$1" in
  get-property)
    [[ $2 == org.freedesktop.portal.Desktop && $3 == /org/freedesktop/portal/desktop && $5 == version ]]
    if [[ $4 == org.freedesktop.portal.ScreenCast && $PORTAL_SCENARIO == missing-public ]]; then
      exit 1
    fi
    echo 'u 4'
    ;;
  --no-legend)
    case "$2" in
      list)
        if [[ $PORTAL_SCENARIO == no-gnome ]]; then
          echo 'org.freedesktop.impl.portal.desktop.gnome-other - - - (activatable)'
        else
          echo 'org.freedesktop.impl.portal.desktop.gnome - - - (activatable)'
        fi
        ;;
      introspect)
        [[ $3 == org.freedesktop.impl.portal.desktop.gnome && $4 == /org/freedesktop/portal/desktop ]]
        # Real busctl exits successfully when the interface is absent.
        case "$5:$PORTAL_SCENARIO" in
          *FileChooser:settings-only|*ScreenCast:missing-backend) ;;
          *FileChooser:*) echo '.SaveFile method s - -' ;;
          *ScreenCast:*) echo '.CreateSession method a{sv} u -' ;;
          *) exit 1 ;;
        esac
        ;;
      *) exit 1 ;;
    esac
    ;;
  *) exit 1 ;;
esac
'''
        )
        busctl.chmod(0o700)

    def probe(self, case, desktop="GNOME"):
        self.calls.write_text("")
        result = subprocess.run(
            ["bash", PROBE],
            env={**os.environ, "PATH": f"{self.bin}:{os.environ['PATH']}",
                 "PORTAL_CALLS": str(self.calls), "PORTAL_SCENARIO": case,
                 "XDG_CURRENT_DESKTOP": desktop},
            capture_output=True, text=True, timeout=10,
        )
        return result, self.calls.read_text()

    def test_gnome_checks_frontend_and_live_backend(self):
        result, calls = self.probe("working", desktop="vendor:GNOME")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("org.freedesktop.portal.FileChooser version", calls)
        self.assertIn("org.freedesktop.portal.ScreenCast version", calls)
        for interface in ("FileChooser", "ScreenCast"):
            self.assertIn(f"introspect {GNOME_BACKEND} /org/freedesktop/portal/desktop "
                          f"org.freedesktop.impl.portal.{interface}", calls)

    def test_missing_public_interface_fails_before_backend(self):
        result, calls = self.probe("missing-public")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not expose ScreenCast", result.stderr)
        self.assertNotIn("introspect", calls)

    def test_settings_only_backend_is_rejected(self):
        result, _ = self.probe("settings-only")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not expose FileChooser.SaveFile", result.stderr)

    def test_missing_backend_screencast_is_rejected(self):
        result, _ = self.probe("missing-backend")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("does not expose ScreenCast.CreateSession", result.stderr)

    def test_other_backends_keep_the_public_interface_check(self):
        result, calls = self.probe("no-gnome")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("introspect", calls)
        result, calls = self.probe("working", desktop="KDE")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("list", calls)
        self.assertEqual(calls.count("get-property"), 2)


if __name__ == "__main__":
    unittest.main()
