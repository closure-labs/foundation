"""Exercise the desktop readiness check with controlled host and scope data."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest


PROBE = Path(__file__).with_name("desktop-host-probe.sh")

HOST_COMMAND = r'''
import os
from pathlib import Path
import sys

command = Path(sys.argv[0]).name
args = sys.argv[1:]
if command == "getenforce":
    print(os.environ.get("HOST_MODE", "Enforcing"))
elif command == "findmnt":
    print("/nix btrfs")
elif command == "systemctl":
    assert args == ["--user", "is-system-running"]
    print("running")
elif command == "nix":
    if args == ["store", "info", "--json"]:
        print("configured store reachable")
    else:
        assert args == ["store", "info", "--store", "daemon", "--json"]
        assert os.environ["MANAGER_SERVICE_STARTED"] == "yes"
        if os.environ.get("DAEMON_UNAVAILABLE"):
            sys.exit(1)
        print("local daemon reachable from the user service")
elif command == "systemd-run":
    scope = ["--user", "--scope", "--quiet", "--collect", "-p", "CPUQuota=100%",
             "-p", "MemoryMax=64M", "-p", "MemorySwapMax=0"]
    service = ["--user", "--quiet", "--wait", "--pipe", "--collect", "--service-type=exec",
               "-p", "RuntimeMaxSec=10s", "-p", "TimeoutStopSec=2s"]
    if args[:len(scope)] == scope:
        child = args[len(scope):]
        assert child[-1] == "/proc/self/cgroup"
        child[-1] = os.environ["FIXTURE_MEMBERSHIP"]
    else:
        assert args[:len(service)] == service
        child = args[len(service):]
        os.environ["MANAGER_SERVICE_STARTED"] = "yes"
        if override := os.environ.get("SERVICE_STORE_OVERRIDE"):
            child[-3] = override
    os.execv(child[0], child)
else:
    sys.exit(f"Unexpected command: {command}")
'''


class DesktopHostProbeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runtime = Path(directory.name)
        self.store = self.runtime / "store"
        self.store.mkdir()
        self.enforce = self.runtime / "enforce"
        self.enforce.write_text("1\n")
        tools = self.runtime / "bin"
        tools.mkdir()
        for name in ("getenforce", "findmnt", "systemctl", "nix", "systemd-run"):
            command = tools / name
            command.write_text(f"#!{sys.executable}\n{HOST_COMMAND}")
            command.chmod(0o700)
        self.cgroup = self.runtime / "cgroup"
        self.scope = self.cgroup / "user.slice/qualification.scope"
        self.scope.mkdir(parents=True)
        for name, value in (("cpu.max", "100000 100000"), ("memory.max", "67108864"), ("memory.swap.max", "0")):
            (self.scope / name).write_text(value + "\n")
        membership = self.runtime / "membership"
        membership.write_text("0::/user.slice/qualification.scope\n")
        wayland = socket.socket(socket.AF_UNIX)
        self.addCleanup(wayland.close)
        wayland.bind(str(self.runtime / "wayland-0"))
        self.environment = {
            "PATH": str(tools) + os.pathsep + os.environ["PATH"],
            "FIXTURE_MEMBERSHIP": str(membership),
            "XDG_SESSION_TYPE": "wayland",
            "XDG_RUNTIME_DIR": str(self.runtime),
            "WAYLAND_DISPLAY": "wayland-0",
            "DISPLAY": ":0",
        }

    def probe(self, strict, **environment):
        return subprocess.run(
            ["bash", "-c", 'source "$1"; shift; foundation_desktop_host_probe "$@"',
             "fixture", str(PROBE.resolve()), "true" if strict else "false", str(self.enforce),
             str(self.store), str(self.cgroup)],
            env={**self.environment, **environment}, capture_output=True, text=True, timeout=10,
        )

    def test_strict_checks_actual_scope_limits_and_nix_from_the_user_service(self):
        result = self.probe(True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Graphical session: wayland", result.stdout)
        self.assertIn("User scope limits: CPU 100000/100000, memory 67108864 bytes, swap 0 bytes", result.stdout)
        self.assertIn("local daemon reachable from the user service", result.stdout)

    def test_strict_requires_enforcing_kernel_and_wayland_endpoint(self):
        self.enforce.write_text("0\n")
        for host_mode, session, display, message in (
            ("Permissive", "wayland", "wayland-0", "SELinux enforcing is required"),
            ("Enforcing", "wayland", "wayland-0", "kernel SELinux mode does not confirm"),
            ("Enforcing", "x11", "wayland-0", "requires a Wayland desktop session"),
            ("Enforcing", "wayland", "not-present", "requires a Wayland desktop session"),
        ):
            with self.subTest(host_mode=host_mode, session=session, display=display):
                result = self.probe(True, HOST_MODE=host_mode, XDG_SESSION_TYPE=session, WAYLAND_DISPLAY=display)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn(message, result.stderr)

    def test_non_strict_x11_keeps_optional_host_scope_diagnostics(self):
        result = self.probe(False, XDG_SESSION_TYPE="x11", DAEMON_UNAVAILABLE="yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Graphical session: x11", result.stdout)
        self.assertIn("Could not verify the host Nix store and local daemon", result.stderr)
        result = self.probe(True, DAEMON_UNAVAILABLE="yes")
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_strict_checks_the_store_in_the_managers_mount_namespace(self):
        other = self.runtime / "different-store"
        other.mkdir()
        for store in (other, self.runtime / "missing-store"):
            with self.subTest(store=store):
                result = self.probe(True, SERVICE_STORE_OVERRIDE=str(store))
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("configured store reachable", result.stdout)
                self.assertNotIn("local daemon reachable from the user service", result.stdout)
                self.assertIn("The desktop and user service need to see the same /nix/store directory", result.stderr)

    def test_detects_incomplete_or_ineffective_cgroup_delegation(self):
        swap = self.scope / "memory.swap.max"
        swap.unlink()
        result = self.probe(True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("does not expose delegated CPU, memory and swap limits", result.stderr)
        swap.write_text("0\n")
        (self.scope / "cpu.max").write_text("max 100000\n")
        result = self.probe(True)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("did not receive the requested CPU, memory and swap limits", result.stderr)


if __name__ == "__main__":
    unittest.main()
