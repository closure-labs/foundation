"""Keep the active Nami generation reachable by the host Nix collector."""

import fcntl
import hashlib
import json
import os
from contextlib import contextmanager
from pathlib import Path
import re
import subprocess
import sys


STORE_PATH = re.compile(r"/nix/store/[0-9abcdfghijklmnpqrsvwxyz]{32}-[A-Za-z0-9+._?=-]+")
ROOT_NAME = re.compile(r"active-[0-9a-f]{64}(?:-[0-9]+)?")


def outputs(generation):
    # Mirror Nami's profile::step_roots. The lock describes requested versions,
    # while this manifest also covers personal changes, runtimes and rollbacks.
    manifest = json.loads(generation.with_suffix(".json").read_bytes())
    if generation.name != f"default-{manifest['generation']}":
        raise ValueError("Nami generation and manifest disagree")
    paths = []
    for group in (manifest["packages"], manifest.get("runtime", [])):
        if not isinstance(group, list):
            raise ValueError("Invalid Nami package list")
        for package in group:
            if not isinstance(package["paths"], list):
                raise ValueError("Invalid Nami package paths")
            paths.extend(package["paths"])  # Flathub entries have no store paths.
    for key in ("home", "services", "etc"):
        if manifest.get(key) is not None:
            paths.append(manifest[key]["path"])
    if not all(STORE_PATH.fullmatch(p) and not p.endswith(".drv") for p in paths):
        raise ValueError("Expected Nami outputs in /nix/store")
    return sorted(set(paths))


def managed_links(directory):
    for link in directory.iterdir():
        if ROOT_NAME.fullmatch(link.name):
            if not link.is_symlink() or not STORE_PATH.fullmatch(os.readlink(link)):
                raise ValueError(f"Unexpected file in Foundation's Nami roots: {link}")
            yield link


@contextmanager
def guard_switch(generation):
    # Nami holds this lock exclusively during apply. Open read-only so that
    # releasing it doesn't trigger another PathChanged event. Older profiles
    # and undo may be unlocked, so also recheck the active link after pruning.
    try:
        handle = (generation.parent / ".apply.lock").open("rb")
    except FileNotFoundError:
        yield
        return
    with handle:
        fcntl.flock(handle, fcntl.LOCK_SH)
        yield


def protect(profile, directory):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    if directory.is_symlink() or directory.stat().st_uid != os.geteuid():
        raise ValueError(f"Expected a private Nami roots directory: {directory}")
    # Activation and the user path unit can observe the same switch.
    with (directory / ".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        for _ in range(3):
            generation = profile.resolve(strict=True)
            paths = outputs(generation)
            # One Nix call registers indirect roots named BASE, BASE-2, ...
            # Use a different base for each set so partial failure never
            # replaces a root protecting the previous generation.
            base = "active-" + hashlib.sha256("\n".join(paths).encode()).hexdigest()
            previous = set(managed_links(directory))
            if paths:
                subprocess.run(["nix-store", "--realise", "--add-root", str(directory / base), *paths],
                               check=True, stdout=subprocess.DEVNULL)
            current = {link for link in managed_links(directory) if link.name.startswith(base)}
            if {os.readlink(link) for link in current} != set(paths):
                raise ValueError("Nix did not register the complete Nami package set")
            with guard_switch(generation):
                if profile.resolve(strict=True) != generation:
                    continue
                for link in previous - current:
                    link.unlink()
                if profile.resolve(strict=True) == generation:
                    return
        raise ValueError("Nami changed during root registration. Retry the switch.")


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Run as the desktop user")
    home = Path.home()
    # Home Manager includes the host Nix tools in its activation PATH. A
    # systemd user manager can start before the login environment is loaded.
    os.environ["PATH"] = os.pathsep.join([
        os.environ.get("PATH", os.defpath), "/var/lib/finite-nix/runtime-bin",
        "/nix/var/nix/profiles/default/bin", "/run/current-system/sw/bin",
    ])
    try:
        protect(home / ".local/state/nami/profile", home / ".local/state/foundation/nami-gcroots")
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Foundation could not protect the active Nami packages from Nix cleanup: {exc}")
