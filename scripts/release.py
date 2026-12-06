#!/usr/bin/env python3
"""Cut version branches and validate the metadata for an exact release tag."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess


VERSION_PATTERN = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"


def release_branch_source(root: Path, version: str, base: str) -> tuple[str, str]:
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Use a full MAJOR.MINOR.PATCH release version without leading zeroes")
    if base == "main" or re.fullmatch(rf"release-{VERSION_PATTERN}", base):
        source = f"refs/remotes/origin/{base}"
    elif re.fullmatch(rf"v{VERSION_PATTERN}", base):
        source = f"refs/tags/{base}"
    else:
        raise ValueError("Start from main, release-X.Y.Z, or vX.Y.Z")

    def commit(ref: str) -> str:
        result = subprocess.run(["git", "rev-parse", "--verify", f"{ref}^{{commit}}"],
                                cwd=root, capture_output=True, text=True)
        if result.returncode != 0:
            raise ValueError(f"No commit at {ref}")
        return result.stdout.strip()

    sha = commit(source)
    tag = f"refs/tags/v{version}"
    result = subprocess.run(["git", "show-ref", "--verify", "--quiet", tag], cwd=root)
    if result.returncode == 0 and commit(tag) != sha:
        raise ValueError(f"v{version} already exists; use that tag to cut its release branch")
    if result.returncode not in (0, 1):
        raise ValueError(f"Could not check whether v{version} exists")
    return f"release-{version}", sha


def cut_release_branch(root: Path, version: str, base: str) -> str:
    if os.environ.get("GITHUB_REPOSITORY") != "closure-labs/foundation":
        raise ValueError("Run Cut release branch from the Foundation repository")
    branch, sha = release_branch_source(root, version, base)
    remote = "repos/closure-labs/foundation/git"
    create = subprocess.run(["gh", "api", "--method", "POST", f"{remote}/refs",
                             "-f", f"ref=refs/heads/{branch}", "-f", f"sha={sha}"],
                            capture_output=True, text=True)
    if create.returncode != 0:
        current = subprocess.run(["gh", "api", f"{remote}/ref/heads/{branch}", "--jq", ".object.sha"],
                                 capture_output=True, text=True)
        if current.returncode != 0:
            raise ValueError(f"Could not create {branch}: {create.stderr.strip()}")
        if current.stdout.strip() != sha:
            raise ValueError(f"{branch} already exists at {current.stdout.strip()}; update it through a pull request")
    return f"{branch} points to {sha}"


def release_metadata(root: Path, tag: str | None = None) -> tuple[str, str]:
    version = (root / "VERSION").read_text().strip()
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("VERSION must contain MAJOR.MINOR.PATCH without leading zeroes")
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Tag must match VERSION: expected v{version}, got {tag}")

    metadata = json.loads((root / "foundation.json").read_text())
    if not isinstance(metadata, dict) or metadata.get("schema") != 1 or metadata.get("version") != version:
        raise ValueError("foundation.json must use schema 1 and its version must match VERSION")

    changelog = (root / "CHANGELOG.md").read_text()
    headings = list(re.finditer(r"^## \[([^\]]+)\](.*)$", changelog, re.MULTILINE))
    releases = [heading for heading in headings if heading[1] == version]
    if len(releases) != 1:
        raise ValueError(f"CHANGELOG.md must have exactly one section for [{version}]")
    heading = releases[0]
    release_date = re.fullmatch(r" - (\d{4}-\d{2}-\d{2})", heading[2])
    if release_date is None:
        raise ValueError("The release changelog section must have an ISO release date")
    date.fromisoformat(release_date[1])
    next_heading = next((item.start() for item in headings if item.start() > heading.start()), len(changelog))
    notes = changelog[heading.end():next_heading].strip()
    # Keep trailing reference links out of GitHub release notes.
    notes = re.split(r"^\[[^\]]+\]: ", notes, maxsplit=1, flags=re.MULTILINE)[0].strip()
    if not re.search(r"^- \S", notes, re.MULTILINE):
        raise ValueError("The release changelog section must contain release notes")
    return version, notes + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    operation = parser.add_mutually_exclusive_group()
    operation.add_argument("--check", action="store_true", help="Validate the prepared release")
    operation.add_argument("--cut-branch", metavar="VERSION", help="Create release-VERSION in GitHub Actions")
    parser.add_argument("--from-ref", help="Source branch or tag for --cut-branch (defaults to main)")
    parser.add_argument("--tag", help="Require the tag to match VERSION")
    parser.add_argument("--notes-file", type=Path, help="Write only this version's release notes")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    try:
        if args.cut_branch is not None:
            if args.tag is not None or args.notes_file is not None:
                parser.error("--cut-branch cannot be combined with --tag or --notes-file")
            print(cut_release_branch(root, args.cut_branch, args.from_ref or "main"))
            return
        if args.from_ref is not None:
            parser.error("--from-ref requires --cut-branch")
        version, notes = release_metadata(root, args.tag)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Release metadata error: {error}\n")
    if args.notes_file is not None:
        args.notes_file.write_text(notes)
    print(f"Release metadata valid: v{version}")


if __name__ == "__main__":
    main()
