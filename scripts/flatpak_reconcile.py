"""Refresh the installer's in-memory state for missing managed user apps."""

import json
import subprocess
import sys


def app_id(package):
    return package["appId"] if isinstance(package, dict) else package


def installed_refs(flatpak):
    listing = subprocess.run(
        [flatpak, "--user", "list", "--app", "--columns=ref:full"],
        check=True,
        capture_output=True,
        text=True,
        timeout=15,
    )
    installed = set()
    for line in listing.stdout.splitlines():
        ref = line.removeprefix("app/")
        name, arch, branch = ref.split("/")
        variants = (name, f"{name}/{arch}", f"{name}//{branch}", ref)
        installed.update(variants)
        installed.update(f"app/{variant}" for variant in variants)
    return installed


def reconcile(flatpak, old, selected):
    recorded = old.get("packages", [])
    selected_ids = {app_id(package) for package in selected.get("packages", [])}
    managed = selected_ids.intersection(app_id(package) for package in recorded)
    if not managed:
        return old

    missing = managed - installed_refs(flatpak)
    return {
        **old,
        "packages": [package for package in recorded if app_id(package) not in missing],
    }


if __name__ == "__main__":
    flatpak, = sys.argv[1:]
    old, selected = sys.stdin.read().split("\0", 1)
    print(json.dumps(reconcile(flatpak, json.loads(old), json.loads(selected))))
