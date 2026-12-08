#!/usr/bin/env python3
"""Preview notes and tag commands for a validated Foundation release tip."""

import argparse
import os
from pathlib import Path
import re
import subprocess
import tempfile

from ci_plan import REPOSITORY, WORKFLOW_PATH, actions_json, complete_inventory, completed_success
from release import MAIN, VERSION_PATTERN, git_commit, git_output, on_first_parent, release_branch, release_metadata


def latest_push(api, workflow_id, branch, sha):
    query = f"workflows/{workflow_id}/runs?event=push&branch={branch}&head_sha={sha}&per_page=10"
    runs = complete_inventory(api(query), "workflow_runs")
    if not runs:
        return None
    numbers = [run.get("run_number") for run in runs]
    if any(type(number) is not int or number < 1 for number in numbers) or len(set(numbers)) != len(runs):
        raise ValueError(f"Ambiguous CI push history for {branch}")
    run = max(runs, key=lambda item: item["run_number"])
    run_id, attempt = run.get("id"), run.get("run_attempt")
    identity = {"id": run_id, "run_number": run["run_number"], "run_attempt": attempt,
                "workflow_id": workflow_id, "path": WORKFLOW_PATH, "event": "push",
                "head_branch": branch, "head_sha": sha, "status": "completed", "conclusion": "success"}

    def matches(candidate):
        return (isinstance(candidate, dict) and all(candidate.get(key) == value for key, value in identity.items())
                and all(isinstance(candidate.get(key), dict) and candidate[key].get("full_name") == REPOSITORY
                        for key in ("repository", "head_repository")))

    if any(type(value) is not int or value < 1 for value in (run_id, attempt)) or not matches(run):
        raise ValueError(f"The latest exact CI push for {branch} must finish successfully")
    jobs = complete_inventory(api(f"runs/{run_id}/attempts/{attempt}/jobs?per_page=100"), "jobs")
    gate = [job for job in jobs if job.get("name") == "CI gate"]
    if (len(gate) != 1 or not completed_success(gate[0]) or gate[0].get("head_sha") != sha
            or gate[0].get("run_id") != run_id or gate[0].get("run_attempt") != attempt
            or not matches(api(f"runs/{run_id}"))):
        raise ValueError(f"The latest exact CI push for {branch} lacks a successful CI gate")
    return run_id, attempt


def release_push_proof(root, api, branch, sha):
    workflow = api("workflows/check.yml")
    workflow_id = workflow.get("id") if isinstance(workflow, dict) else None
    if (type(workflow_id) is not int or workflow_id < 1 or workflow.get("path") != WORKFLOW_PATH
            or workflow.get("state") != "active"):
        raise ValueError("Canonical CI workflow is unavailable")
    proof = latest_push(api, workflow_id, branch, sha)
    if proof is not None:
        return branch, proof

    history = api(f"workflows/{workflow_id}/runs?event=push&branch={branch}&per_page=1")
    if (not isinstance(history, dict) or type(history.get("total_count")) is not int
            or history["total_count"] != 0 or history.get("workflow_runs") != []):
        raise ValueError(f"Wait for an exact CI push on {branch} before tagging")
    proof = latest_push(api, workflow_id, "main", sha)
    if proof is None or not on_first_parent(root, sha, git_commit(root, MAIN)):
        raise ValueError(f"The {branch} tip needs a successful exact CI push on its release line or main's first-parent history")
    return "main", proof


def prepared_notes(root, version, branch, sha):
    with tempfile.TemporaryDirectory() as directory:
        prepared = Path(directory)
        for name in ("VERSION", "foundation.json", "CHANGELOG.md"):
            (prepared / name).write_text(git_output(root, "show", f"{sha}:{name}") + "\n")
        _, notes = release_metadata(prepared, f"v{version}", branch)
        changelog = (prepared / "CHANGELOG.md").read_text()
    unreleased = list(re.finditer(r"^## \[Unreleased\](.*)$", changelog, re.MULTILINE))
    if len(unreleased) != 1 or unreleased[0][1].strip():
        raise ValueError("CHANGELOG.md must have exactly one ## [Unreleased] section before tagging")
    contents = re.split(r"^## |^\[[^\]]+\]: ", changelog[unreleased[0].end():], maxsplit=1, flags=re.MULTILINE)[0]
    if contents.strip():
        raise ValueError("Move the Unreleased entries into the dated release section before tagging")
    return notes


def preview(root, version, api):
    if not re.fullmatch(VERSION_PATTERN, version):
        raise ValueError("Use a stable MAJOR.MINOR.PATCH version without a v prefix")
    branch, tag = release_branch(version), f"v{version}"
    existing = subprocess.run(["git", "ls-remote", "--exit-code", "--refs", "origin", f"refs/tags/{tag}"],
                              cwd=root, capture_output=True)
    if existing.returncode == 0:
        raise ValueError(f"{tag} already exists. Review its original tag-push Prepare release run.")
    if existing.returncode != 2:
        raise ValueError(f"Could not verify that {tag} is available")
    git_output(root, "fetch", "--no-tags", "--refmap=", "origin", f"refs/heads/{branch}")
    sha = git_commit(root, "FETCH_HEAD")
    notes = prepared_notes(root, version, branch, sha)
    ci_branch, (run_id, attempt) = release_push_proof(root, api, branch, sha)
    return f"""## Foundation {tag} release preview

`{branch}` at `{sha}` passed [CI gate on {ci_branch}](https://github.com/{REPOSITORY}/actions/runs/{run_id}/attempts/{attempt}).

From a checkout of this repository, run the following after reviewing the notes. The tag push starts full release validation and prepares a draft for review.

```sh
git fetch --no-tags origin refs/heads/{branch} &&
test "$(git rev-parse --verify 'FETCH_HEAD^{{commit}}')" = "{sha}" &&
git tag -a {tag} {sha} -m 'Foundation {tag}' &&
git push origin refs/tags/{tag}
```

### Release notes

{notes}"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN", "")
    try:
        if not token:
            raise ValueError("GH_TOKEN with Actions read access is required")
        print(preview(Path(__file__).resolve().parents[1], args.version,
                      lambda endpoint: actions_json(endpoint, token)), end="")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        parser.exit(1, f"Release preview error: {error}\n")


if __name__ == "__main__":
    main()
