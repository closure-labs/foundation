#!/usr/bin/env python3
"""Advance the matching Nixpkgs, Home Manager, System Manager and Stylix pins together."""
from pathlib import Path
import re
import subprocess
import urllib.error
import urllib.request
import tomllib


PINS = ".tack/pins.toml"
LOCK = ".tack/pins.lock.json"
STABLE_PINS = ("nixpkgs", "home-manager", "foundation-stylix", "system-manager")


def stable_urls(series):
    return {
        "nixpkgs": f"https://flakehub.com/f/DeterminateSystems/nixpkgs-{series}-chilled/0.1",
        "home-manager": f"https://flakehub.com/f/nix-community/home-manager/0.{series.replace('.', '')}",
        "system-manager": f"github:numtide/system-manager/release-{series}",
        "foundation-stylix": f"github:nix-community/stylix/release-{series}",
    }


def stable_series(root):
    """Read the Nixpkgs series and verify the accompanying declarations."""
    groups = tomllib.loads((root / PINS).read_text())["inputs"]
    pkgs = re.fullmatch(
        r"https://flakehub\.com/f/DeterminateSystems/nixpkgs-(\d{2})\.(05|11)-chilled/0\.1",
        groups["core"]["nixpkgs"]["url"],
    )
    if pkgs is None:
        raise ValueError("Expected a stable Nixpkgs URL")
    version = ".".join(pkgs.groups())
    urls = stable_urls(version)
    if groups["core"]["home-manager"]["url"] != urls["home-manager"]:
        raise ValueError("Stable Home Manager must match the Nixpkgs series")
    if groups["desktop-integration"]["foundation-stylix"]["url"] != urls["foundation-stylix"]:
        raise ValueError("Stable Stylix must match the Nixpkgs series")
    if groups["desktop-integration"]["system-manager"]["url"] != urls["system-manager"]:
        raise ValueError("Stable System Manager must match the Nixpkgs series")
    return version


def next_series(current):
    year, month = map(int, current.split("."))
    year, month = (year, 11) if month == 5 else (year + 1, 5)
    return f"{year:02d}.{month:02d}"


def available(candidate):
    branches = (
        ("NixOS/nixpkgs", "nixos-" + candidate),
        ("nix-community/home-manager", "release-" + candidate),
        ("nix-community/stylix", "release-" + candidate),
        ("numtide/system-manager", "release-" + candidate),
    )
    for repository, branch in branches:
        result = subprocess.run(["git", "ls-remote", "--exit-code", "--heads", "https://github.com/" + repository + ".git", "refs/heads/" + branch], timeout=30, capture_output=True)
        if result.returncode == 2:
            print(f"{repository} does not have a {branch} branch yet")
            return False
        result.check_returncode()
    urls = stable_urls(candidate)
    for url in (urls["nixpkgs"], urls["home-manager"]):
        try:
            with urllib.request.urlopen(url, timeout=30):
                pass
        except urllib.error.HTTPError as error:
            if error.code == 404:
                print("The next stable mirrors are not available")
                return False
            raise
    return True


def advance(root):
    current = stable_series(root)
    candidate = next_series(current)
    if not available(candidate):
        return False

    pins, lock = root / PINS, root / LOCK
    before = {path: path.read_bytes() for path in (pins, lock)}
    text = before[pins].decode("utf-8")
    current_urls, candidate_urls = stable_urls(current), stable_urls(candidate)
    for name in STABLE_PINS:
        pattern = r"^([ \t]*url[ \t]*=[ \t]*)([\"'])" + re.escape(current_urls[name]) + r"\2"
        text, count = re.subn(pattern, lambda match: f"{match[1]}{match[2]}{candidate_urls[name]}{match[2]}",
                              text, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"Expected one stable URL declaration for {name}")
    try:
        pins.write_bytes(text.encode("utf-8"))
        subprocess.run(
            ["nix", "run", "--no-update-lock-file", "path:.#tack", "--", "update", *STABLE_PINS],
            cwd=root, check=True,
        )
    except BaseException:
        for path, contents in before.items():
            path.write_bytes(contents)
        raise
    print(f"Advanced the stable Tack pins from {current} to {candidate}")
    return True


if __name__ == "__main__":
    advance(Path(__file__).resolve().parents[1])
