#!/usr/bin/env python3
"""Prepare one checked Foundation diff on a disposable worker checkout."""
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import parse_qs, urlsplit


LOCK = Path(".tack/pins.lock.json")
DESKTOP = "nixpkgs-desktop"
DESKTOP_REV = "ced91d24b0b32998495cb4424f61fb42d5e04f9a"
CHECKS = {
    "foundation-activation": ["profile-command"],
    "foundation-chromium": ["browser-launchers", "password-managers"],
    "foundation-yq": ["desktop-security", "profile-generation", "ci-graph"],
    "foundation-ffmpeg": ["desktop-security", "check-tack-pins", "ci-graph"],
}


def output(*args):
    return subprocess.check_output(args, text=True, timeout=300).strip()


def github(endpoint):
    return json.loads(output("gh", "api", "repos/" + endpoint))


def checked_revision(value):
    if not isinstance(value, str) or not re.fullmatch("[0-9a-f]{40}", value):
        raise ValueError("Missing or invalid commit")
    return value


def merged(repo, number):
    pr = github(f"{repo}/pulls/{number}")
    return checked_revision(pr["merge_commit_sha"]) if pr["merged"] is True else None


def contains(repo, commit, revision):
    comparison = github(f"{repo}/compare/{commit}...{revision}?per_page=1")
    return comparison["merge_base_commit"]["sha"] == commit


def pinned_version(channel, attr):
    return output("nix", "eval", "--raw", "--no-write-lock-file",
                  f"path:.#lib.inputs.{channel}.legacyPackages.x86_64-linux.{attr}.version")


def release(version):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,2}", version):
        raise ValueError("Unrecognized release version")
    return tuple(map(int, version.split(".")))


def replace_once(path, old, new):
    content = path.read_text()
    if content.count(old) != 1:
        raise ValueError(f"Review changed source in {path}")
    return content.replace(old, new)


def expect(path, *known):
    if hashlib.sha256(path.read_bytes()).hexdigest() not in known:
        raise ValueError(f"Review modified workaround in {path}")


def activation(lock):
    script = Path("modules/home/activation/_home.nix")
    if "home-manager/issues/9598" not in script.read_text():
        return {}
    expect(script, "b23f70938b4682ae0dc0dc290b0b69cbac6ed73a1939c96e2a575a7ec8830988")
    repo = "nix-community/home-manager"
    pin = lock["home-manager"]
    url = urlsplit(pin["url"])
    if (pin["type"] != "tarball" or url.netloc != "api.flakehub.com"
            or not url.path.startswith("/f/pinned/" + repo + "/")):
        raise ValueError("Expected the Home Manager FlakeHub pin")
    revision, = parse_qs(url.query)["rev"]
    fix = merged(repo, 10320)
    if fix and contains(repo, fix, checked_revision(revision)):
        # Keep the feature identity intact for the public composition graph.
        return {script: "{ ... }: { }\n"}
    return {}


def chromium(lock):
    module = Path("modules/apps/ungoogled-chromium/_home.nix")
    marker = "default = true; # 1Password/arboard#261"
    if marker not in module.read_text() or not merged("1Password/arboard", 261):
        return {}
    version = pinned_version("nixpkgs", "_1password-gui")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){2,3}", version):
        raise ValueError("Unrecognized 1Password version")
    print(f"Merge blocker: verify 1Password {version} ships the fix and test paste and cursor size on GNOME Wayland.")
    docs = Path("docs/CONFIGURATION.md")
    return {
        module: replace_once(module, marker, "default = false;"),
        docs: replace_once(docs, """Foundation uses XWayland for Ungoogled Chromium when `DISPLAY` is available.
This works around a [clipboard format mismatch](https://github.com/1Password/arboard/pull/261).
To try native Wayland again, set `foundation.ungoogledChromium.useXWayland = false;`""",
                           """Ungoogled Chromium uses native Wayland in a GNOME Wayland session.
For older 1Password releases with a [clipboard format mismatch](https://github.com/1Password/arboard/pull/261),
set `foundation.ungoogledChromium.useXWayland = true;`"""),
    }


def yq(lock):
    module = Path("modules/providers/nixpkgs/_yq.nix")
    if "_yq-x-net.patch" not in module.read_text():
        return {}
    if release(pinned_version("nixpkgs", "yq-go")) < (4, 55, 1):
        return {}
    patch = module.with_name("_yq-x-net.patch")
    expect(module, "5d873e08addc3e962216eb6735436a937037a70b00fec2f68877a3ead575b526",
           "718377dd49c720cac5ce4a9e9dbb5ce6b72a544bde580f6bd36e729674e9ada9")
    expect(patch, "231f440170a4007d63fe6a2e614db3b98a972b5b2cfab8310c5d652e315f849e")
    checks = Path("modules/ci/_checks.nix")
    graph = Path("modules/ci/_graph.json")
    # The graph enumerates all files in the feature. ci-graph independently
    # compares this update against Nix's generated graph.
    updated = json.loads(graph.read_text())
    updated["features"]["providers/nixpkgs"]["files"].remove(str(patch))
    return {
        module: "pkgs: pkgs.yq-go\n", patch: None,
        graph: json.dumps(updated, separators=(",", ":"), ensure_ascii=False, sort_keys=True) + "\n",
        checks: replace_once(checks,
            "grep -E 'dep[[:space:]]+golang.org/x/net[[:space:]]+v0[.]65[.]0[[:space:]]' build-info",
            """awk '$1 == "dep" && $2 == "golang.org/x/net" {
            count++
            split($3, v, "[.]")
            good = ($3 ~ /^v0[.][0-9]+[.][0-9]+$/ && v[2]+0 >= 65)
            if (getline > 0 && $1 == "=>") good = 0
          } END { exit !(count == 1 && good) }' build-info"""),
    }


def ffmpeg(lock):
    if DESKTOP not in lock:
        return {}
    info = lock[DESKTOP]
    if (info["owner"], info["repo"], info["rev"]) != ("NixOS", "nixpkgs", DESKTOP_REV):
        raise ValueError("Desktop snapshot changed")
    version = pinned_version("nixpkgs-weekly", "ffmpeg-headless")
    family = release(version)
    if family[:2] == (8, 1):
        fixes = ["a4024c9db1a0100bdcdd8e403a24397ec1575859", "572719fc3d06f5c0259765cffff08b8f5fedfec9"]
    elif family >= (9, 1):
        fixes = ["24ad423d908cd595c983b6c503ddb0ee94901ba2", "3dd257f99b5cdc1bf38e1cadff1e34ec559c7b7c"]
    else:
        return {}
    if not all(contains("FFmpeg/FFmpeg", fix, "n" + version) for fix in fixes):
        return {}
    pins = Path(".tack/pins.toml")
    flake = Path("flake.nix")
    tests = Path("tests/check-tack-pins.py")
    docs = Path("docs/API.md")
    del lock[DESKTOP]
    del lock["$declared"][DESKTOP]
    # Alias the public input in one place instead of changing every feature
    # descriptor, user profile, and release-line consumer.
    return {
        LOCK: json.dumps(lock, indent=2, ensure_ascii=False) + "\n",
        pins: replace_once(pins, f"""# FFmpeg fixes for CVE-2026-135736 and CVE-2026-135743. Keep this
# snapshot immutable until the shared channels include both fixes.
[inputs.desktop-integration.nixpkgs-desktop]
url = "github:NixOS/nixpkgs/{DESKTOP_REV}"

""", ""),
        flake: replace_once(flake, "// {inherit self;};", "// {inherit self; nixpkgs-desktop = pins.nixpkgs-weekly;};"),
        tests: replace_once(tests, ', "nixpkgs-desktop"}', '}\nassert "nixpkgs-desktop" not in pins'),
        docs: replace_once(docs, """The desktop
snapshot temporarily supplies Zenity, Bitwarden Desktop, Gear Lever, Impression,
Refine, Warehouse and the Software Center build dependencies. Retire that pin when
the shared channels provide FFmpeg with both CVE-2026-135736 and CVE-2026-135743
fixed and the desktop closure check passes.""",
                           "The desktop\nattribute now shares the weekly Nixpkgs input."),
    }


RECIPES = {"foundation-chromium": chromium, "foundation-activation": activation,
           "foundation-yq": yq, "foundation-ffmpeg": ffmpeg}


def prepare(key):
    changes = RECIPES[key](json.loads(LOCK.read_text()))
    if not changes:
        print(f"{key} has no eligible change")
        return
    original = {path: path.read_bytes() for path in changes}
    try:
        for path, content in changes.items():
            if content is None:
                path.unlink()
            else:
                path.write_text(content)
        subprocess.run(["nix", "build", "--no-link", "--no-write-lock-file",
                        *["path:.#checks.x86_64-linux." + name for name in CHECKS[key]]],
                       check=True, timeout=5400)
    except BaseException:
        for path, data in original.items():
            path.write_bytes(data)
        raise


if __name__ == "__main__":
    prepare(sys.argv[1])
