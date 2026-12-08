"""Exercise backend selection through the nixGL-wrapped ChatGPT launcher."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile


launcher = sys.argv[1]
uri = "codex://foundation-fixture?value=--ozone-platform=x11"
arguments = [uri, "argument with spaces"]
native = "--ozone-platform=wayland"
x11 = "--ozone-platform=x11"
environment = os.environ.copy()
for option in ("WAYLAND_DISPLAY", "WAYLAND_SOCKET", "NIXOS_OZONE_WL", "XDG_SESSION_TYPE"):
    environment.pop(option, None)


def check(actual, expected, *, pass_fds=(), **settings):
    process = subprocess.run(
        [launcher, *actual],
        env={**environment, **settings},
        pass_fds=pass_fds,
        capture_output=True,
        text=True,
        check=True,
    )
    received = process.stdout.splitlines()
    assert received == expected, (actual, received, expected)


check(arguments, arguments, XDG_SESSION_TYPE="wayland")
with tempfile.TemporaryDirectory(prefix="foundation-wl-") as runtime, socket.socket(socket.AF_UNIX) as display:
    endpoint = Path(runtime) / "wayland-0"
    display.bind(str(endpoint))
    display.listen()
    relative = {"XDG_RUNTIME_DIR": runtime, "WAYLAND_DISPLAY": endpoint.name}
    absolute = {"WAYLAND_DISPLAY": str(endpoint)}
    check(arguments, [native, *arguments], **relative, DISPLAY=":5")
    check(arguments, [native, *arguments], **absolute, NIXOS_OZONE_WL="1")
    check(arguments, arguments, **relative, NIXOS_OZONE_WL="")
    check(arguments, arguments, **relative, XDG_SESSION_TYPE="x11")
    check(arguments, arguments, XDG_RUNTIME_DIR=runtime, WAYLAND_DISPLAY="missing")
    (Path(runtime) / "regular-file").touch()
    check(arguments, arguments, XDG_RUNTIME_DIR=runtime, WAYLAND_DISPLAY="regular-file")

    check([x11, *arguments], [x11, *arguments], **relative)
    check(["--ozone-platform", "x11", *arguments], [x11, *arguments], **relative)
    check([*arguments, "--ozone-platform=auto"], [*arguments, "--ozone-platform=auto"], **relative)
    check(["--ozone-platform", uri], ["--ozone-platform", uri], **relative)
    check(["--", x11, uri], [native, "--", x11, uri], **relative)

client, server = socket.socketpair()
with client, server:
    check(arguments, [native, *arguments], pass_fds=(client.fileno(),), WAYLAND_SOCKET=str(client.fileno()))
