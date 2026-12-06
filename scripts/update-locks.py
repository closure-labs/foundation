#!/usr/bin/env python3
"""Refresh Tack sources or upgrade the vendored Tack tool."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import tomllib

TACK = ["nix", "run", "--no-update-lock-file", "path:.#tack", "--"]
# These sources are fixed on purpose. Use a separate review for explicit upgrades.
FIXED = {
    "devenv": ("development", "cachix/devenv"),
    "import-tree": ("core", "denful/import-tree"),
    "tack-tool": ("tooling", "manic-systems/tack"),
}
ROLLING_EXCLUSIONS = ",".join(("gen", "tooling", *FIXED))


def read_tack_resolver(root, entry, revision):
    owner, repo = FIXED["tack-tool"][1].split("/")
    identity = {"type": "github", "owner": owner, "repo": repo, "rev": revision}
    nar_hash = entry.get("narHash")
    if (any(entry.get(key) != value for key, value in identity.items())
            or not isinstance(nar_hash, str) or not re.fullmatch(r"sha256-[A-Za-z0-9+/]{43}=", nar_hash)):
        raise ValueError("The Tack tool lock must identify the requested GitHub source by hash")
    fetch = {**identity, "narHash": nar_hash}
    expression = "(builtins.fetchTree (builtins.fromJSON " + json.dumps(json.dumps(fetch)) + ")).outPath"
    source = Path(subprocess.check_output(
        ["nix", "--extra-experimental-features", "nix-command flakes fetch-tree",
         "eval", "--raw", "--expr", expression], cwd=root, text=True,
    ).strip())
    license_file = source / "LICENSE"
    if not source.is_absolute() or license_file.is_symlink() or not license_file.is_file():
        raise ValueError("Tack's locked source does not contain its license")
    if license_file.read_bytes() != (root / ".tack/LICENSE").read_bytes():
        raise ValueError("The upstream Tack license changed; review the vendored license separately")
    resolver = source / ".tack/default.nix"
    if resolver.is_symlink() or resolver.parent.is_symlink() or not resolver.is_file():
        raise ValueError("Tack's locked source does not contain its generated resolver")
    subprocess.run(["nix-instantiate", "--parse", str(resolver)], cwd=root, check=True,
                   stdout=subprocess.DEVNULL)
    return resolver.read_bytes()


def update_tack_tool(root, text, target, revision, before):
    directory = root / ".tack"
    pins, lock, resolver = (directory / name for name in ("pins.toml", "pins.lock.json", "default.nix"))
    before = {**before, resolver: resolver.read_bytes()}
    previous = json.loads(before[lock])
    updated_lock = before[lock]
    entry = previous.get("tack-tool", {})
    if previous["$declared"].get("tack-tool") != target or entry.get("rev") != revision:
        with TemporaryDirectory(prefix=".vendor-lock-", dir=directory) as temporary:
            stage = Path(temporary)
            (stage / pins.name).write_text(text)
            (stage / lock.name).write_bytes(before[lock])
            (stage / resolver.name).write_bytes(before[resolver])
            # Nix still resolves the current tool from the checkout while Tack
            # prepares the proposed lock in isolation.
            subprocess.run([*TACK, "update", "tack-tool"], cwd=root, check=True,
                           env={**os.environ, "TACK_DIR": str(stage)})
            updated_lock = (stage / lock.name).read_bytes()
        candidate = json.loads(updated_lock)
        entry = candidate.get("tack-tool", {})
        previous["$declared"]["tack-tool"] = target
        previous["tack-tool"] = entry
        if candidate != previous:
            raise ValueError("A vendor update may only change the Tack tool pin")
    updated_resolver = read_tack_resolver(root, entry, revision)
    updates = {pins: text.encode(), lock: updated_lock, resolver: updated_resolver}
    changed = [path for path in updates if updates[path] != before[path]]
    if not changed:
        return
    with TemporaryDirectory(prefix=".vendor-", dir=directory) as temporary:
        pending = Path(temporary)
        for path in changed:
            mode = path.stat().st_mode & 0o777
            for suffix, contents in (("", updates[path]), (".previous", before[path])):
                target_file = pending / (path.name + suffix)
                target_file.write_bytes(contents)
                target_file.chmod(mode)
        if any(path.read_bytes() != contents for path, contents in before.items()):
            raise ValueError("Tack files changed during the vendor update")
        published = []
        try:
            for path in changed:
                (pending / path.name).replace(path)
                published.append(path)
        except BaseException:
            for path in reversed(published):
                (pending / (path.name + ".previous")).replace(path)
            raise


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
    if current == target and pin != "tack-tool":
        return
    header = re.escape(f"[inputs.{group}.{pin}]")
    pattern = rf'(?m)^({header}[ \t]*\n(?:(?!\[)[^\n]*\n)*?url[ \t]*=[ \t]*)"{re.escape(current)}"'
    text, count = re.subn(pattern, lambda m: m[1] + f'"{target}"', text)
    if count != 1:
        raise ValueError("Expected exactly one matching URL in the fixed pin section")
    if pin == "tack-tool":
        update_tack_tool(root, text, target, revision, before)
        return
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
