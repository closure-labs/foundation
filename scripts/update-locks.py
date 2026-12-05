#!/usr/bin/env python3
"""Refresh Tack sources and keep gen paired with the selected Den."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import tomllib

TACK = ["nix", "run", "--no-update-lock-file", "path:.#tack", "--"]
# These sources are fixed on purpose. Use a separate review for explicit upgrades.
FIXED = {
    "devenv": ("development", "cachix/devenv"),
    "import-tree": ("core", "denful/import-tree"),
    "tack-tool": ("tooling", "manic-systems/tack"),
}
ROLLING_EXCLUSIONS = ",".join(("gen", "tooling", *FIXED))


def update_exact(root, pin, revision):
    if not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise ValueError("Expected a full lowercase commit SHA")
    group, repository = FIXED[pin]
    pins, lock = root / ".tack/pins.toml", root / ".tack/pins.lock.json"
    before = {path: path.read_bytes() for path in (pins, lock)}
    text = pins.read_text()
    current = tomllib.loads(text)["inputs"][group][pin]["url"]
    if not current.startswith(f"github:{repository}/"):
        raise ValueError("The pin's source repository changed")
    target = f"github:{repository}/{revision}"
    if current == target:
        return
    header = re.escape(f"[inputs.{group}.{pin}]")
    pattern = rf'(?m)^({header}[ \t]*\n(?:(?!\[)[^\n]*\n)*?url[ \t]*=[ \t]*)"{re.escape(current)}"'
    text, count = re.subn(pattern, lambda m: m[1] + f'"{target}"', text)
    if count != 1:
        raise ValueError("Expected exactly one matching URL in the fixed pin section")
    try:
        pins.write_text(text)
        subprocess.run([*TACK, "update", pin], cwd=root, check=True)
        locked = json.loads(lock.read_text())
        if locked["$declared"].get(pin) != target or locked[pin].get("rev") != revision:
            raise ValueError("Tack did not lock the requested exact revision")
    except BaseException:
        for path, contents in before.items():
            path.write_bytes(contents)
        raise


def update(root):
    pins = root / ".tack/pins.toml"
    lock = root / ".tack/pins.lock.json"
    before = {path: path.read_bytes() for path in (pins, lock)}
    try:
        subprocess.run([*TACK, "update", "--exclude", ROLLING_EXCLUSIONS], cwd=root, check=True)
        expression = (
            'let pins = import (builtins.toPath ' + json.dumps(str(root / ".tack"))
            + ') {}; in (builtins.fromJSON (builtins.readFile '
            '(pins.den.outPath + "/templates/ci/flake.lock"))).nodes.gen.locked.rev'
        )
        rev = subprocess.check_output(
            ["nix", "eval", "--impure", "--raw", "--expr", expression], cwd=root, text=True
        ).strip()
        if not re.fullmatch(r"[a-f0-9]{40}", rev):
            raise ValueError("Den does not advertise a valid tested gen revision")
        text, count = re.subn(
            r'(?m)^url = "github:sini/gen/[a-f0-9]{40}"$',
            f'url = "github:sini/gen/{rev}"', pins.read_text(),
        )
        if count != 1:
            raise ValueError("Expected one explicit gen pin")
        if text.encode() != before[pins]:
            pins.write_text(text)
            subprocess.run([*TACK, "update", "gen"], cwd=root, check=True)
    except BaseException:
        for path, contents in before.items():
            path.write_bytes(contents)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pin", choices=sorted(FIXED))
    parser.add_argument("--revision")
    args = parser.parse_args()
    if bool(args.pin) != bool(args.revision):
        parser.error("--pin and --revision must be provided together")
    root = Path(__file__).resolve().parents[1]
    if args.pin:
        update_exact(root, args.pin, args.revision)
    else:
        update(root)
