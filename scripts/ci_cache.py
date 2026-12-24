"""Prepare signed cache publication after a successful main push."""
import os
from pathlib import Path
import re
import subprocess


PILOT = (
    "path:.#packages.x86_64-linux.xinux-software-center.gui",
    "path:.#devShells.x86_64-linux.ci.yq",
)
FULL = (
    "path:.#checks.x86_64-linux.home",
    "path:.#packages.x86_64-linux.role-cache",
    "path:.#packages.x86_64-linux.xinux-software-center",
)


def store_path(path):
    if not re.fullmatch(r"/nix/store/[a-z0-9]{32}-[a-zA-Z0-9+._?=-]+", path):
        raise ValueError(f"Invalid cache output path {path!r}")
    return path


def prepare(scope, cache, summary):
    if scope == "pilot":
        missing = {}
        for root in PILOT:
            output = store_path(subprocess.check_output([
                "nix", "eval", "--raw", "--no-update-lock-file", root + ".outPath",
            ], text=True).strip())
            # Check signed metadata only. A miss or a failed lookup must never
            # skip a build, and a warm GUI need not be downloaded to publish yq.
            result = subprocess.run([
                "nix", "store", "verify", "--store", f"https://{cache}.cachix.org",
                "--no-contents", "--sigs-needed", "1", output,
            ])
            if result.returncode:
                missing[root] = output
            state = "needs realization" if result.returncode else "already signed"
            print(f"- `{output}` — {state}", file=summary)
        if not missing:
            return []
        roots = list(missing)
    elif scope == "full":
        roots = FULL
    else:
        raise ValueError("FOUNDATION_CACHIX_SCOPE must be pilot, full or unset")

    outputs = subprocess.check_output([
        "nix", "build", "--no-link", "--no-update-lock-file", "--print-out-paths",
        "--print-build-logs", *roots,
    ], text=True).splitlines()
    if len(set(outputs)) != len(roots) or len(outputs) != len(roots):
        raise ValueError("Expected a distinct output for each cache root")
    if scope == "pilot" and set(outputs) != set(missing.values()):
        raise ValueError("Built paths do not match evaluated pilot roots")
    return [store_path(path) for path in outputs]


def main():
    scope = os.environ.get("FOUNDATION_CACHIX_SCOPE") or "full"
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
        print("### Foundation cache publication", file=summary)
        paths = prepare(scope, os.environ["FOUNDATION_CACHIX_CACHE"], summary)
        print(f"\nSelected {len(paths)} roots for upload in {scope} mode.", file=summary)
    if paths:
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            print("paths=" + " ".join(paths), file=output)


if __name__ == "__main__":
    main()
