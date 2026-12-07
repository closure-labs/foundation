#!/usr/bin/env python3
"""Cut maintenance branches and validate exact Foundation release tags."""

import argparse
from datetime import date
import json
import os
from pathlib import Path
import re
import subprocess


NUMBER_PATTERN = r"(?:0|[1-9][0-9]*)"
SERIES_PATTERN = rf"{NUMBER_PATTERN}\.{NUMBER_PATTERN}"
VERSION_PATTERN = rf"{SERIES_PATTERN}\.{NUMBER_PATTERN}"
RELEASE_BRANCH_PATTERN = rf"release-{SERIES_PATTERN}"
SHA_PATTERN = r"[0-9a-f]{40}"
MAIN = "refs/remotes/origin/main"


def release_branch(version: str) -> str:
    match = re.fullmatch(rf"({SERIES_PATTERN})(?:\.{NUMBER_PATTERN})?", version)
    if match is None:
        raise ValueError("Use MAJOR.MINOR or MAJOR.MINOR.PATCH without leading zeroes")
    return f"release-{match[1]}"


def git_output(root: Path, *args: str) -> str:
    result = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(result.stderr.strip() or f"git {args[0]} failed")
    return result.stdout.strip()


def git_commit(root: Path, ref: str) -> str:
    try:
        return git_output(root, "rev-parse", "--verify", f"{ref}^{{commit}}")
    except ValueError as error:
        raise ValueError(f"No commit at {ref}") from error


def release_branch_source(root: Path, version: str, base: str) -> tuple[str, str]:
    branch = release_branch(version)
    if base == "main" or re.fullmatch(RELEASE_BRANCH_PATTERN, base):
        source = f"refs/remotes/origin/{base}"
    elif re.fullmatch(rf"v{VERSION_PATTERN}", base):
        source = f"refs/tags/{base}"
    else:
        raise ValueError("Start from main, release-X.Y, or vX.Y.Z")

    sha = git_commit(root, source)
    if re.fullmatch(VERSION_PATTERN, version):
        tag = f"refs/tags/v{version}"
        result = subprocess.run(["git", "show-ref", "--verify", "--quiet", tag], cwd=root)
        if result.returncode == 0 and git_commit(root, tag) != sha:
            raise ValueError(f"v{version} already exists. Use that tag or request the release line by X.Y.")
        if result.returncode not in (0, 1):
            raise ValueError(f"Could not check whether v{version} exists")
    return branch, sha


def on_first_parent(root: Path, sha: str, tip: str) -> bool:
    return sha in git_output(root, "rev-list", "--first-parent", tip).splitlines()


def bumped_release_line(root: Path, sha: str, before_sha: str) -> tuple[str, str] | None:
    if not all(re.fullmatch(SHA_PATTERN, value) for value in (sha, before_sha)):
        raise ValueError("Use the full before and after SHAs from the successful main push CI run")
    tip = git_commit(root, MAIN)
    if not on_first_parent(root, sha, tip):
        raise ValueError(f"{sha} is outside the first-parent history of origin/main")
    if before_sha == "0" * 40:
        return None
    if before_sha == sha or not on_first_parent(root, before_sha, sha):
        raise ValueError(f"The previous main tip {before_sha} must precede {sha} on its first-parent history")

    def series(commit: str) -> tuple[int, int]:
        version = git_output(root, "show", f"{commit}:VERSION")
        if not re.fullmatch(VERSION_PATTERN, version):
            raise ValueError(f"Invalid VERSION at {commit}")
        major, minor, _ = map(int, version.split("."))
        return major, minor

    current = series(sha)
    if current <= series(before_sha):
        return None
    return f"release-{current[0]}.{current[1]}", sha


def resolve_release_tag(root: Path, tag: str, expected_sha: str | None = None) -> str:
    if not re.fullmatch(rf"v{VERSION_PATTERN}", tag):
        raise ValueError("Use a stable vMAJOR.MINOR.PATCH tag")
    sha = git_commit(root, f"refs/tags/{tag}")
    if expected_sha is not None:
        if not re.fullmatch(SHA_PATTERN, expected_sha) or git_commit(root, expected_sha) != sha:
            raise ValueError(f"{tag} does not identify the expected release commit")
    branch = release_branch(tag[1:])
    tip = git_commit(root, f"refs/remotes/origin/{branch}")
    if not on_first_parent(root, sha, tip):
        raise ValueError(f"{tag} must be on the first-parent history of {branch}")
    return sha


def require_release_protection(repo: str, branch: str) -> None:
    result = subprocess.run(["gh", "api", f"{repo}/rules/branches/{branch}"], capture_output=True, text=True)
    if result.returncode != 0:
        raise ValueError(f"Could not verify the release rules for {branch}: {result.stderr.strip()}")
    rules = json.loads(result.stdout)
    rule_types = {rule["type"] for rule in rules}
    review = any(rule["type"] == "pull_request" and rule["parameters"].get("required_approving_review_count", 0) >= 1
                 for rule in rules)
    gate = any(
        check.get("context") == "CI gate" and check.get("integration_id") == 15368
        for rule in rules if rule["type"] == "required_status_checks"
        for check in rule["parameters"]["required_status_checks"]
    )
    if not {"deletion", "non_fast_forward"} <= rule_types or not (review and gate):
        raise ValueError(f"Install the release-line ruleset before cutting {branch}")


def create_release_branch(branch: str, sha: str) -> str:
    if os.environ.get("GITHUB_REPOSITORY") != "closure-labs/foundation":
        raise ValueError("Run Cut release line from the Foundation repository")
    repo = "repos/closure-labs/foundation"
    require_release_protection(repo, branch)
    remote = f"{repo}/git"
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


def cut_release_branch(root: Path, version: str, base: str) -> str:
    return create_release_branch(*release_branch_source(root, version, base))


def cut_after_ci(root: Path, sha: str, before_sha: str) -> str:
    proposal = bumped_release_line(root, sha, before_sha)
    if proposal is None:
        return f"No new release line at {sha}"
    branch, sha = proposal
    current = subprocess.run(["git", "rev-parse", "--verify", f"refs/remotes/origin/{branch}^{{commit}}"],
                             cwd=root, capture_output=True, text=True)
    if current.returncode == 0 and on_first_parent(root, sha, current.stdout.strip()):
        return f"{branch} already contains {sha}"
    return create_release_branch(branch, sha)


def release_metadata(root: Path, tag: str | None = None, branch: str | None = None) -> tuple[str, str]:
    version = (root / "VERSION").read_text().strip()
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("VERSION must contain MAJOR.MINOR.PATCH without leading zeroes")
    if tag is not None and tag != f"v{version}":
        raise ValueError(f"Tag must match VERSION: expected v{version}, got {tag}")
    if branch is not None and branch != release_branch(version):
        raise ValueError(f"VERSION {version} belongs to {release_branch(version)}, not {branch}")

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
    operation.add_argument("--cut-branch", metavar="VERSION", help="Create release-MAJOR.MINOR in GitHub Actions")
    operation.add_argument("--cut-after-ci", metavar="SHA", help="Cut a new release line after exact main push CI")
    operation.add_argument("--resolve-tag", metavar="TAG", help="Resolve a stable tag on its release line")
    parser.add_argument("--from-ref", help="Source branch or tag for --cut-branch (defaults to main)")
    parser.add_argument("--before-sha", help="The previous main tip from the same push as --cut-after-ci")
    parser.add_argument("--expected-sha", help="Require --resolve-tag to match the supplied commit or tag SHA")
    parser.add_argument("--tag", help="Require the tag to match VERSION")
    parser.add_argument("--branch", help="Require the maintenance branch to match VERSION")
    parser.add_argument("--notes-file", type=Path, help="Write only this version's release notes")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    if args.from_ref is not None and args.cut_branch is None:
        parser.error("--from-ref requires --cut-branch")
    if (args.before_sha is None) != (args.cut_after_ci is None):
        parser.error("--before-sha and --cut-after-ci must be supplied together")
    if args.expected_sha is not None and args.resolve_tag is None:
        parser.error("--expected-sha requires --resolve-tag")
    ref_operation = any(value is not None for value in (args.cut_branch, args.cut_after_ci, args.resolve_tag))
    if ref_operation and any(value is not None for value in (args.tag, args.branch, args.notes_file)):
        parser.error("Ref operations cannot be combined with --tag, --branch or --notes-file")
    try:
        if args.cut_branch is not None:
            print(cut_release_branch(root, args.cut_branch, args.from_ref or "main"))
            return
        if args.cut_after_ci is not None:
            print(cut_after_ci(root, args.cut_after_ci, args.before_sha))
            return
        if args.resolve_tag is not None:
            print(resolve_release_tag(root, args.resolve_tag, args.expected_sha))
            return
        version, notes = release_metadata(root, args.tag, args.branch)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Release metadata error: {error}\n")
    if args.notes_file is not None:
        args.notes_file.write_text(notes)
    print(f"Release metadata valid: v{version}")


if __name__ == "__main__":
    main()
