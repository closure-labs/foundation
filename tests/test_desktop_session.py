"""Check session classification with controlled runtime environment and sockets."""

import os
from pathlib import Path
import socket
import subprocess
import tempfile
import unittest


DETECTOR = os.environ.get("FOUNDATION_SESSION_DETECTOR") or (
    Path(__file__).resolve().parents[1] / "modules/home/desktop-session/_detect.sh"
)


class DesktopSessionTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.runtime = Path(directory.name)
        self.x11_sockets = self.runtime / "X11"
        self.x11_sockets.mkdir()

    def bind(self, path):
        connection = socket.socket(socket.AF_UNIX)
        self.addCleanup(connection.close)
        connection.bind(str(path))

    def classify(self, pass_fds=(), **variables):
        output = subprocess.check_output(
            ["bash", "-eu", "-c", 'source "$1"; foundation_session_type "$2"',
             "fixture", str(DETECTOR), str(self.x11_sockets)],
            env={"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(self.runtime), **variables},
            pass_fds=pass_fds, text=True, timeout=5,
        )
        return output.strip()

    def test_session_metadata_distinguishes_wayland_with_xwayland_from_xorg(self):
        self.bind(self.runtime / "wayland-0")
        self.bind(self.x11_sockets / "X0")
        for session in ("wayland", "x11"):
            with self.subTest(session=session):
                self.assertEqual(self.classify(XDG_SESSION_TYPE=session, WAYLAND_DISPLAY="wayland-0",
                                               DISPLAY=":0"), session)

    def test_prefers_advertised_wayland_socket_over_xwayland_socket(self):
        wayland = self.runtime / "my compositor"
        self.bind(wayland)
        self.bind(self.x11_sockets / "X12")
        self.assertEqual(self.classify(WAYLAND_DISPLAY=wayland.name, DISPLAY=":12.0"), "wayland")
        self.assertEqual(self.classify(WAYLAND_DISPLAY=str(wayland), XDG_RUNTIME_DIR=""), "wayland")

    def test_accepts_an_inherited_wayland_connection(self):
        client, compositor = socket.socketpair()
        with client, compositor:
            descriptor = client.fileno()
            self.assertEqual(self.classify(pass_fds=(descriptor,), WAYLAND_SOCKET=str(descriptor)), "wayland")

    def test_falls_back_to_an_advertised_local_x11_socket(self):
        self.bind(self.x11_sockets / "X7")
        (self.runtime / "not-a-socket").touch()
        self.assertEqual(self.classify(WAYLAND_DISPLAY="not-a-socket", DISPLAY="unix:7.0"), "x11")
        self.assertEqual(self.classify(WAYLAND_DISPLAY="missing", DISPLAY=":11"), "unknown")

    def test_tty_and_ssh_do_not_infer_desktop_sessions_from_shared_sockets(self):
        self.bind(self.runtime / "wayland-0")
        self.bind(self.x11_sockets / "X1")
        self.assertEqual(self.classify(XDG_SESSION_TYPE="tty", DISPLAY=":1"), "tty")
        self.assertEqual(self.classify(SSH_CONNECTION="connected", WAYLAND_DISPLAY="wayland-0",
                                       DISPLAY=":1"), "unknown")
        self.assertEqual(self.classify(DISPLAY="localhost:10.0"), "unknown")
        self.assertEqual(self.classify(), "unknown")


if __name__ == "__main__":
    unittest.main()
