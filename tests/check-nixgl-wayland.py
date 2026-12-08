"""Exercise shared backend preferences and ChatGPT's Ozone selection."""

import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile


generic, offload, chatgpt = sys.argv[1:]
uri = "codex://foundation-fixture?value=--ozone-platform=x11"
arguments = [uri, "argument with spaces"]
native = "--ozone-platform=wayland"
x11 = "--ozone-platform=x11"
environment = os.environ.copy()
for option in (
    "WAYLAND_DISPLAY", "WAYLAND_SOCKET", "NIXOS_OZONE_WL", "XDG_SESSION_TYPE", "DISPLAY",
    "GDK_BACKEND", "QT_QPA_PLATFORM", "ELECTRON_OZONE_PLATFORM_HINT", "DRI_PRIME",
):
    environment.pop(option, None)


def capture(executable, actual, *, pass_fds=(), **settings):
    process = subprocess.run(
        [executable, *actual],
        env={**environment, **settings},
        pass_fds=pass_fds,
        capture_output=True,
        text=True,
        check=True,
    )
    return process.stdout.splitlines()


def check(actual, expected, **settings):
    received = capture(chatgpt, actual, **settings)
    assert received == expected, (actual, received, expected)


def check_backend(executable, flags, expected, **settings):
    received = capture(executable, ["--backend-probe", *flags], DISPLAY=":5", **settings)
    assert received == [*expected, *flags], (flags, settings, received, expected)


unset = "<unset>"
wayland_settings = ["wayland", ":5", "wayland,x11", "wayland;xcb", "auto", unset]
fallback_settings = [unset, ":5", unset, unset, unset, unset]

check(arguments, arguments, XDG_SESSION_TYPE="wayland")
check_backend(generic, [], fallback_settings)
with tempfile.TemporaryDirectory(prefix="foundation-wl-") as runtime, socket.socket(socket.AF_UNIX) as display:
    endpoint = Path(runtime) / "wayland-0"
    display.bind(str(endpoint))
    display.listen()
    relative = {"XDG_RUNTIME_DIR": runtime, "WAYLAND_DISPLAY": endpoint.name}
    absolute = {"WAYLAND_DISPLAY": str(endpoint)}
    check_backend(generic, [], wayland_settings, **relative)
    check_backend(offload, [], [*wayland_settings[:-1], "1"], **absolute)
    check_backend(generic, [], ["x11", *fallback_settings[1:]], **relative, XDG_SESSION_TYPE="x11")
    check_backend(generic, [], fallback_settings, WAYLAND_DISPLAY=str(endpoint) + "-missing")
    check_backend(generic, [x11, uri], fallback_settings, **relative)
    check_backend(generic, ["--ozone-platform", "x11", uri], fallback_settings, **relative)
    check_backend(generic, ["-platform", "xcb", uri], fallback_settings, **relative)
    check_backend(generic, ["--", x11, uri], wayland_settings, **relative)
    check_backend(generic, [], [unset, ":5", "x11", "xcb", unset, unset],
                  **relative, GDK_BACKEND="x11", QT_QPA_PLATFORM="xcb")
    check_backend(generic, [], ["wayland", ":5", "", "minimal", "", unset],
                  **relative, GDK_BACKEND="", QT_QPA_PLATFORM="minimal", ELECTRON_OZONE_PLATFORM_HINT="")
    check_backend(generic, [], [*wayland_settings[:4], unset, unset], **relative, NIXOS_OZONE_WL="")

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
