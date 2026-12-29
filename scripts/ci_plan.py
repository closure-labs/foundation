#!/usr/bin/env python3
"""Plan affected Nix checks and validate the required CI gate. Unknowns run full."""

import argparse
from http.client import HTTPException
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import urllib.request


ROOT = Path(__file__).resolve().parents[1]
GRAPH_PATH = "modules/ci/_graph.json"
CASE_PROFILES = json.loads((ROOT / "modules/ci/profiles/_cases.json").read_text())
SCHEMA4, HOSTS, LEGACY = (list(CASE_PROFILES[group]) for group in ("schema4", "hosts", "legacy"))
FULL_CHECKS = json.loads((ROOT / GRAPH_PATH).read_text())["plans"]["full"]["checks"]
# Standard profile matrices use default policy/root values. Changes to their
# shared owners must also exercise restrictive policies, invalid inputs and
# explicit roots through the Nix contract suite, even with an unchanged graph.
CONTRACT_OWNERS = {"providers/nami", "providers/nixpkgs", "home/construction", "flake/exports", "hosts/os/bluefin"}
# Standalone entry points only. The runner executes every script in this list.
CONTRACT_SCRIPTS = (
    "tests/nix_feature_validation.py",
    "tests/nix_package_policy_validation.py",
    "tests/nix_config_root_validation.py",
    "tests/nix_bluefin_ownership_validation.py",
    "tests/nix_profile_validation.py",
    "tests/nix_editor_validation.py",
    "tests/nix_helper_source_validation.py",
)
REPOSITORY = "closure-labs/foundation"
WORKFLOW_PATH = ".github/workflows/check.yml"
MAIN_REF = "refs/heads/main"
QUEUE_BRANCH = re.compile(r"gh-readonly-queue/main/pr-[1-9][0-9]*-[a-f0-9]{7,40}")
PROOF_JOBS = {
    "Fixtures and workflows": "Run fixtures, workflow lint, and release metadata checks",
    "Nix build and profile evaluation": "Build the default profile and evaluate selectable modules",
    "CI gate": "Require every check to pass",
}
QUEUE_STEP = "Verify exact main merge-queue validation"
FULL_MAIN_STEP = "Check release metadata for full main validation"


def closure(graph, schema, roots):
    if type(schema) is not int or schema != 4:
        raise ValueError("Unsupported home profile schema; expected schema 4")
    visited = set()
    def visit(name, trail):
        if name in trail:
            raise ValueError("Dependency cycle")
        if name not in graph["features"]:
            raise ValueError("Missing dependency")
        if name in visited:
            return
        feature = graph["features"][name]
        for dependency in feature["dependencies"]:
            visit(dependency, trail | {name})
        visited.add(name)
    for name in roots:
        visit(name, set())
    return visited


def load_graph(path=None, validate_sources=False):
    graph = json.loads((Path(path) if path else ROOT / GRAPH_PATH).read_text())
    if type(graph.get("schema")) is not int or graph["schema"] != 1:
        raise ValueError("Unsupported dependency graph")
    if graph["fullChecks"] != FULL_CHECKS or set(graph["checks"]) != set(FULL_CHECKS):
        raise ValueError("Unsupported check set")
    if (graph["plans"]["full"]["checks"] != FULL_CHECKS
            or not graph["plans"]["automation"]["checks"]
            or any(name not in FULL_CHECKS for name in graph["plans"]["automation"]["checks"])):
        raise ValueError("Invalid flake CI plan targets")
    owners = set()
    for name, feature in graph["features"].items():
        directory = "modules/" + name + "/"
        if feature["directory"] != directory or not feature["files"]:
            raise ValueError("Invalid feature ownership")
        for file in feature["files"]:
            if not file.startswith(directory) or ".." in PurePosixPath(file).parts or file in owners:
                raise ValueError("Ambiguous feature ownership")
            owners.add(file)
    closure(graph, 4, graph["features"])
    for group, profiles in CASE_PROFILES.items():
        if set(graph["cases"][group]) != set(profiles):
            raise ValueError("Stale profile cases")
        for case in graph["cases"][group].values():
            closure(graph, case["schema"], case["roots"])
    for check in graph["checks"].values():
        closure(graph, check["schema"], check["roots"])
    if validate_sources:
        generated = subprocess.check_output(
            ["nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", str(ROOT / "modules/ci/_graph.nix")],
            text=True, stderr=subprocess.PIPE)
        if graph != json.loads(generated):
            raise ValueError("Stale dependency graph")
    return graph


def graph_digest(graph):
    import hashlib
    return hashlib.sha256(json.dumps(graph, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def documentation(path):
    if path == "docs/ARCHITECTURE.md":
        return False
    return (path in {"README.md", "CHANGELOG.md", "CONTRIBUTING.md", "SECURITY.md"}
            or (path.startswith("docs/") and path.endswith((".md", ".txt", ".json")))
            or (path.startswith(".great_cto/") and path.endswith(".md")))


# Preserve every byte except a pinned action SHA and its same-major version label.
ACTION_PIN = re.compile(
    r"(?P<prefix>[ \t]*(?:- )?uses: )(?P<action>[A-Za-z0-9_.-]+/[A-Za-z0-9_./-]+)"
    r"@(?P<sha>[a-f0-9]{40})(?P<gap>[ \t]+)# v(?P<version>[0-9]+(?:\.[0-9]+){0,2})(?P<end>[ \t]*)"
)


def action_pin_update(before, after):
    old, new = before.splitlines(keepends=True), after.splitlines(keepends=True)
    if len(old) != len(new) or old == new:
        return False
    for left, right in zip(old, new):
        if left == right:
            continue
        a, b = ACTION_PIN.fullmatch(left.rstrip("\n")), ACTION_PIN.fullmatch(right.rstrip("\n"))
        if not a or not b:
            return False
        if any(a[k] != b[k] for k in ("prefix", "action", "gap", "end")):
            return False
        av, bv = tuple(map(int, a['version'].split('.'))), tuple(map(int, b['version'].split('.')))
        if av[0] != bv[0] or bv < av or a['sha'] == b['sha']:
            return False
        if left.endswith("\n") != right.endswith("\n"):
            return False
    return True


def action_pins_only(paths, base, cwd=None):
    cwd = cwd or ROOT
    try:
        head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=cwd, text=True, stderr=subprocess.PIPE).strip()
        actual = changed_paths(base, head, cwd=cwd)
        if actual is None or sorted(set(actual)) != paths:
            return False
        found = False
        for path in paths:
            if documentation(path):
                continue
            if not re.fullmatch(r"\.github/workflows/[A-Za-z0-9_.-]+\.ya?ml", path):
                return False
            # Require regular files on both sides; additions/deletions/renames fail closed.
            contents, modes = [], []
            for rev in (base, head):
                mode = subprocess.check_output(["git", "ls-tree", rev, "--", path], cwd=cwd, text=True, stderr=subprocess.PIPE)
                if not mode.startswith("100644 blob ") and not mode.startswith("100755 blob "):
                    return False
                modes.append(mode.split()[0])
                contents.append(subprocess.check_output(["git", "show", f"{rev}:{path}"], cwd=cwd, text=True, stderr=subprocess.PIPE))
            if modes[0] != modes[1] or not action_pin_update(*contents):
                return False
            found = True
        return found
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False


def contract_scripts_only(paths, base):
    """Recheck the complete PR merge diff in fixtures, validation and the gate."""
    env = os.environ
    if (not paths or not all(path in CONTRACT_SCRIPTS for path in paths)
            or env.get("GITHUB_REPOSITORY") != REPOSITORY or env.get("GITHUB_EVENT_NAME") != "pull_request"
            or env.get("GITHUB_BASE_REF") != "main"
            or not re.fullmatch(r"refs/pull/[1-9][0-9]*/merge", env.get("GITHUB_REF", ""))):
        return False
    try:
        commits = subprocess.check_output(
            ["git", "rev-list", "--parents", "-1", "HEAD"], cwd=ROOT, text=True, stderr=subprocess.PIPE).split()
        if len(commits) != 3 or commits[:2] != [env.get("GITHUB_SHA"), base]:
            return False
        changes = subprocess.check_output(
            ["git", "diff", "--raw", "--no-abbrev", "--no-renames", "--no-ext-diff", base, "HEAD", "--"],
            cwd=ROOT, text=True, stderr=subprocess.PIPE).splitlines()
        # Only content edits to existing, non-executable regular files.
        return len(changes) == len(paths) and all(
            line.startswith(":100644 100644 ") and line.endswith(" M\t" + path)
            for line, path in zip(changes, paths))
    except (OSError, UnicodeError, subprocess.SubprocessError):
        return False


def make_plan(paths, full=False, baseline=None, graph=None):
    if paths is not None:
        if (not isinstance(paths, list) or any(not isinstance(p, str) or not p
                or PurePosixPath(p).is_absolute() or ".." in PurePosixPath(p).parts for p in paths)):
            raise ValueError("Invalid changed paths")
        paths = sorted(set(paths))
    plan = {"schema": 2, "mode": "full", "paths": paths, "schema4": list(SCHEMA4),
            "hosts": list(HOSTS), "legacy": list(LEGACY), "contracts": True,
            "checks": list(FULL_CHECKS), "baseline": None, "graph": None}
    if full or not paths or not isinstance(baseline, str) or not re.fullmatch(r"[a-f0-9]{40}", baseline):
        return plan
    try:
        graph = graph if graph is not None else load_graph()
        owners = {file: name for name, feature in graph["features"].items() for file in feature["files"]}
        contracts = contract_scripts_only(paths, baseline)
        if contracts or action_pins_only(paths, baseline):
            plan.update(mode="automation", contracts=contracts, baseline=baseline,
                        graph=graph_digest(graph), checks=list(graph["plans"]["automation"]["checks"]),
                        schema4=[], hosts=[], legacy=[])
            return plan
        affected = set()
        for path in paths:
            if path in owners:
                affected.add(owners[path])
            elif not documentation(path):
                return plan
        selections = {group: [name for name, case in graph["cases"][group].items()
                       if affected & closure(graph, case["schema"], case["roots"])]
                      for group in ("schema4", "hosts", "legacy")}
        checks = [name for name in FULL_CHECKS if affected & closure(
            graph, graph["checks"][name]["schema"], graph["checks"][name]["roots"])]
        if affected:
            checks += [name for name in ("check-tack-pins", "ci-graph") if name not in checks]
        plan.update(mode="focused" if affected else "docs", contracts=bool(affected & CONTRACT_OWNERS), baseline=baseline,
                    graph=graph_digest(graph), checks=checks, **selections)
        return plan
    except (OSError, ValueError, KeyError, TypeError):
        return plan


def validate_plan(plan):
    if (not isinstance(plan, dict) or type(plan.get("schema")) is not int or plan.get("schema") != 2
            or type(plan.get("contracts")) is not bool or not isinstance(plan.get("mode"), str)
            or plan.get("mode") not in {"docs", "automation", "focused", "full"}):
        raise ValueError("Missing or unsupported CI plan")
    if plan["mode"] != "full" and (not isinstance(plan.get("baseline"), str)
                                  or not re.fullmatch(r"[a-f0-9]{40}", plan["baseline"])):
        raise ValueError("A shortened plan needs a verified green base commit")
    expected = make_plan(plan.get("paths"), full=plan["mode"] == "full", baseline=plan.get("baseline"))
    # Recompute every selection: an omitted case, empty focused plan, extra key
    # or mismatched mode must never authorize a skipped check.
    if plan != expected:
        raise ValueError("CI plan does not match its changed paths")
    return plan


def requires_full(event, ref, requested=False):
    return requested or not (event == "pull_request" or (event == "push" and ref == MAIN_REF))


def changed_paths(base, head, cwd=None):
    if (not all(isinstance(sha, str) and re.fullmatch(r"[a-f0-9]{40}", sha) and sha != "0" * 40
                for sha in (base, head))):
        return None
    try:
        # Disable rename detection so moving a module to/from docs cannot hide
        # either path. An unavailable/shallow base selects the full suite.
        data = subprocess.check_output(["git", "diff", "--no-renames", "--name-only", "-z", base, head, "--"], stderr=subprocess.PIPE, cwd=cwd)
        return [p.decode("utf-8") for p in data.split(b"\0") if p]
    except (subprocess.CalledProcessError, UnicodeDecodeError):
        return None


def baseline_green(repository, sha, token=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*/[A-Za-z0-9][A-Za-z0-9_.-]*", repository or "") or not re.fullmatch(r"[a-f0-9]{40}", sha or ""):
        return False
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "Foundation-CI-plan"}
    if token:
        headers["Authorization"] = "Bearer " + token
    url = f"https://api.github.com/repos/{repository}/commits/{sha}/check-runs?check_name=CI%20gate&per_page=100"
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as response:
            checks = json.load(response)["check_runs"]
        if not isinstance(checks, list):
            return False
        return any(isinstance(c, dict) and c.get("name") == "CI gate" and c.get("head_sha") == sha
                   and c.get("status") == "completed" and c.get("conclusion") == "success"
                   and isinstance(c.get("app"), dict) and c["app"].get("id") == 15368 for c in checks)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def actions_json(endpoint, token):
    request = urllib.request.Request(
        f"https://api.github.com/repos/{REPOSITORY}/actions/{endpoint}",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "Foundation-CI-proof",
                 "Authorization": "Bearer " + token},
    )
    limit = 512 * 1024
    with urllib.request.urlopen(request, timeout=5) as response:
        body = response.read(limit + 1)
    if len(body) > limit:
        raise ValueError("GitHub response is too large")
    return json.loads(body)


def complete_inventory(value, key):
    items = value.get(key) if isinstance(value, dict) else None
    if (not isinstance(items, list) or type(value.get("total_count")) is not int
            or value["total_count"] != len(items) or any(not isinstance(item, dict) for item in items)):
        raise ValueError("Incomplete GitHub Actions inventory")
    return items


def completed_success(value):
    return value.get("status") == "completed" and value.get("conclusion") == "success"


def merge_queue_proof(sha, api):
    return full_ci_proof(sha, api, main=False)


def proof_step(steps, name):
    matches = [step for step in steps if isinstance(step, dict) and step.get("name") == name]
    if len(matches) != 1 or matches[0].get("status") != "completed":
        raise ValueError("Missing, unfinished or ambiguous CI step")
    return matches[0].get("conclusion")


def full_ci_proof(sha, api, *, main):
    """Validate the latest exact producer, including any delegated queue build."""
    if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{40}", sha) or sha == "0" * 40:
        raise ValueError("Invalid checkout revision")
    workflow = api("workflows/check.yml")
    if (not isinstance(workflow, dict) or type(workflow.get("id")) is not int or workflow["id"] < 1
            or workflow.get("path") != WORKFLOW_PATH or workflow.get("state") != "active"):
        raise ValueError("Canonical CI workflow is unavailable")

    producer = "event=push&branch=main" if main else "event=merge_group"
    query = f"workflows/{workflow['id']}/runs?{producer}&head_sha={sha}&per_page=10"
    runs = complete_inventory(api(query), "workflow_runs")
    if not runs:
        raise ValueError("No matching CI run")
    for key in ("id", "run_number"):
        values = [run.get(key) for run in runs]
        if any(type(value) is not int or value < 1 for value in values) or len(set(values)) != len(runs):
            raise ValueError("Ambiguous CI run inventory")
    latest = max(runs, key=lambda run: run["run_number"])
    run_id = latest["id"]
    endpoint = f"runs/{run_id}"
    run = api(endpoint)
    attempt = latest.get("run_attempt")
    if (not isinstance(run, dict) or type(attempt) is not int or attempt < 1
            or run.get("id") != run_id or run.get("run_number") != latest["run_number"]
            or type(run.get("run_attempt")) is not int or run["run_attempt"] != attempt
            or run.get("workflow_id") != workflow["id"] or run.get("path") != WORKFLOW_PATH
            or run.get("event") != ("push" if main else "merge_group") or run.get("head_sha") != sha
            or not isinstance(run.get("head_branch"), str)
            or not (run["head_branch"] == "main" if main else QUEUE_BRANCH.fullmatch(run["head_branch"]))
            or any(not isinstance(run.get(key), dict) or run[key].get("full_name") != REPOSITORY
                   for key in ("repository", "head_repository")) or not completed_success(run)):
        raise ValueError("Latest CI attempt cannot be reused")

    jobs = complete_inventory(api(f"{endpoint}/attempts/{attempt}/jobs?per_page=100"), "jobs")
    proof = {"runId": run_id, "runAttempt": attempt}
    required = {}
    for name in PROOF_JOBS:
        matches = [job for job in jobs if job.get("name") == name]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous CI job")
        job = matches[0]
        if (job.get("status") != "completed" or job.get("head_sha") != sha
                or job.get("run_id") != run_id or type(job.get("run_attempt")) is not int
                or job["run_attempt"] != attempt):
            raise ValueError("A required CI job did not validate this attempt")
        required[name] = job

    fixtures = required["Fixtures and workflows"].get("steps")
    if not isinstance(fixtures, list):
        raise ValueError("Missing fixture steps")
    # New main runs explicitly check metadata only under a full plan. Earlier
    # runs identified a full plan with a proof step in the Nix job instead.
    early = main and any(isinstance(s, dict) and s.get("name") in (QUEUE_STEP, FULL_MAIN_STEP) for s in fixtures)
    delegated = False
    if early:
        if proof_step(fixtures, QUEUE_STEP) != "success" or proof_step(fixtures, FULL_MAIN_STEP) != "success":
            raise ValueError("The main push did not select full validation")
        delegated = proof_step(fixtures, PROOF_JOBS["Fixtures and workflows"]) == "skipped"
    for name, step_name in PROOF_JOBS.items():
        job = required[name]
        steps = job.get("steps")
        if delegated and name == "Nix build and profile evaluation":
            if job.get("conclusion") != "skipped":
                raise ValueError("Expected a delegated Nix job")
            proof["queue"] = merge_queue_proof(sha, api)
            continue
        if not completed_success(job) or not isinstance(steps, list):
            raise ValueError("A required CI job did not succeed")
        result = proof_step(steps, step_name)
        if delegated and name == "Fixtures and workflows":
            continue
        if main and not early and name == "Nix build and profile evaluation":
            # Only a full main plan runs this step. Focused plans share the
            # same build step name and cannot by themselves prove full CI.
            if proof_step(steps, "Reuse full validation from the main merge queue") != "success":
                raise ValueError("The main push did not select full validation")
            if result == "skipped":
                proof["queue"] = merge_queue_proof(sha, api)
                continue
        if result != "success":
            raise ValueError("A required CI step did not succeed")

    # Attempt-specific jobs stay readable after a rerun starts. Verify the
    # current producer and its place in the inventory again before reuse.
    current = api(endpoint)
    identity = ("id", "run_number", "workflow_id", "path", "head_sha", "head_branch",
                "event", "repository", "head_repository", "run_attempt", "status", "conclusion")
    if not isinstance(current, dict) or any(current.get(key) != run.get(key) for key in identity):
        raise ValueError("CI attempt changed during verification")
    refreshed = complete_inventory(api(query), "workflow_runs")
    if refreshed != runs:
        raise ValueError("CI run inventory changed during verification")
    return proof


def verified_queue(environment):
    token = environment.get("GH_TOKEN")
    sha = environment.get("GITHUB_SHA")
    if (environment.get("GITHUB_EVENT_NAME") != "push" or environment.get("GITHUB_REF") != MAIN_REF
            or environment.get("GITHUB_REPOSITORY") != REPOSITORY or environment.get("CI_FULL") != "false"
            or environment.get("GITHUB_WORKFLOW_REF") != f"{REPOSITORY}/{WORKFLOW_PATH}@{MAIN_REF}" or not token):
        return None
    try:
        if subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip() != sha:
            return None
        return {"target": sha, **merge_queue_proof(sha, lambda endpoint: actions_json(endpoint, token))}
    except (HTTPException, OSError, ValueError, subprocess.SubprocessError):
        return None


def report_queue_proof(environment):
    proof = verified_queue(environment)
    if proof:
        run_id, attempt = proof["runId"], proof["runAttempt"]
        message = (f"Reused successful full [merge-queue CI run {run_id}, attempt {attempt}]"
                   f"(https://github.com/{REPOSITORY}/actions/runs/{run_id}/attempts/{attempt}).")
    else:
        message = "No verified merge-queue proof. Running normal checks."
    print(message)
    if environment.get("GITHUB_STEP_SUMMARY"):
        with Path(environment["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            summary.write(message + "\n")
    if proof:
        with Path(environment["GITHUB_OUTPUT"]).open("a") as output:
            print("proof=" + json.dumps(proof, separators=(",", ":")), file=output)


def matching_main(sha, cwd=ROOT):
    """Select the newest first-parent match before looking at any CI results."""
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=cwd, stderr=subprocess.PIPE)

    if (not re.fullmatch("[a-f0-9]{40}", sha or "")
            or git("rev-parse", "HEAD").decode().strip() != sha):
        raise ValueError("Unexpected release checkout")

    def inputs(commit):
        # Top-level trees bind every nested object, filename and mode. Permit
        # only the contents of a regular, separately validated changelog to vary.
        entries = git("ls-tree", "-z", commit).split(b"\0")
        files = [entry for entry in entries if not re.fullmatch(
            rb"100644 blob [a-f0-9]{40}\tCHANGELOG\.md", entry)]
        if len(entries) != len(files) + 1:
            raise ValueError("Expected one regular release changelog")
        return files

    target = inputs(sha)
    history = git("rev-list", "--first-parent", "refs/remotes/origin/main").decode().splitlines()
    if sha in history:
        return sha
    for commit in history[:100]:
        if inputs(commit) == target:
            return commit
    raise ValueError("No matching main revision")


def backport_proof(env, api, cwd=ROOT):
    event, ref = env.get("GITHUB_EVENT_NAME"), env.get("GITHUB_REF", "")
    if (env.get("GITHUB_REPOSITORY") != REPOSITORY or env.get("CI_FULL") != "false"
            or env.get("GITHUB_WORKFLOW_REF") != f"{REPOSITORY}/{WORKFLOW_PATH}@{ref}"):
        raise ValueError("Not an ordinary Foundation CI run")
    if event == "push" and ref.startswith("refs/heads/"):
        branch = ref.removeprefix("refs/heads/")
    elif (event == "pull_request" and re.fullmatch(r"refs/pull/[1-9][0-9]*/merge", ref)
          and env.get("CI_HEAD_REPO") == REPOSITORY):
        branch = env.get("GITHUB_BASE_REF", "")
    else:
        raise ValueError("Not a release push or same-repository PR")
    if not re.fullmatch(r"release-(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", branch):
        raise ValueError("Not a maintenance branch")
    sha = env.get("GITHUB_SHA")
    source = matching_main(sha, cwd)
    proof = full_ci_proof(source, api, main=True)
    return {"branch": branch, "target": sha, "main": source, **proof}


def verified_backport(env):
    token = env.get("GH_TOKEN")
    if not token:
        return None
    try:
        return backport_proof(env, lambda endpoint: actions_json(endpoint, token))
    except (HTTPException, OSError, ValueError, subprocess.SubprocessError):
        return None


def report_backport(env):
    proof = verified_backport(env)
    if not proof:
        print("No verified main match. Running normal checks.")
        return
    # Run the same branch-specific check as tests/ci.sh on this checkout.
    subprocess.run([sys.executable, "scripts/release.py", "--check", "--branch", proof["branch"]],
                   check=True, cwd=ROOT, env={k: v for k, v in env.items() if k != "GH_TOKEN"})
    message = f"Matched `{proof['target']}` to main `{proof['main']}` and checked {proof['branch']} metadata."
    for label, run in (("main", proof), ("merge queue", proof.get("queue"))):
        if run:
            url = f"https://github.com/{REPOSITORY}/actions/runs/{run['runId']}/attempts/{run['runAttempt']}"
            message += f" [{label} CI]({url})"
    print(message)
    if env.get("GITHUB_STEP_SUMMARY"):
        with Path(env["GITHUB_STEP_SUMMARY"]).open("a") as summary:
            print(message, file=summary)
    with Path(env["GITHUB_OUTPUT"]).open("a") as output:
        print("proof=" + json.dumps(proof, separators=(",", ":")), file=output)


def with_baseline(plan, sha, repository, token=None):
    if not plan.get("paths") or not baseline_green(repository, sha, token):
        return make_plan(plan.get("paths"), full=True)
    try:
        graph = load_graph(validate_sources=True)
        base_graph = json.loads(subprocess.check_output(
            ["git", "show", f"{sha}:{GRAPH_PATH}"], cwd=ROOT, text=True, stderr=subprocess.PIPE))
        if base_graph != graph:
            raise ValueError("Dependency graph changed since base")
        return validate_plan(make_plan(plan["paths"], baseline=sha, graph=graph))
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        print("No unchanged validated graph; running full validation.", file=sys.stderr)
        return make_plan(plan["paths"], full=True)


def check_gate(plan, fixtures, nix, *, full=False, backport=None, queue=None):
    validate_plan(plan)
    if fixtures != "success":
        raise ValueError(f"Fixtures and plan did not succeed: {fixtures}")
    if full and plan["mode"] != "full":
        raise ValueError("This event requires full validation")
    if queue:
        if backport or full or plan["mode"] != "full" or nix != "skipped":
            raise ValueError("Invalid merge-queue delegation")
        proof = verified_queue(os.environ)
        if not proof or json.dumps(proof, separators=(",", ":")) != queue:
            raise ValueError("Merge-queue validation changed before the CI gate")
        return
    if backport:
        # The fixtures job may have finished before a producer was rerun.
        proof = verified_backport(os.environ)
        if (plan["mode"] != "full" or nix != "skipped" or not proof
                or json.dumps(proof, separators=(",", ":")) != backport):
            raise ValueError("Backport validation changed before the CI gate")
        return
    expected = "skipped" if plan["mode"] == "docs" else "success"
    if nix != expected:
        raise ValueError(f"{plan['mode']} plan requires Nix result {expected}, got {nix}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("plan", "gate", "queue-proof", "backport-proof"))
    args = parser.parse_args()
    try:
        if args.operation == "queue-proof":
            report_queue_proof(os.environ)
            return
        if args.operation == "backport-proof":
            report_backport(os.environ)
            return
        full = requires_full(os.environ.get("GITHUB_EVENT_NAME"), os.environ.get("GITHUB_REF"),
                             os.environ.get("CI_FULL") == "true")
        if args.operation == "gate":
            plan = json.loads(os.environ.get("CI_PLAN", ""))
            check_gate(plan, os.environ.get("FIXTURES_RESULT"), os.environ.get("NIX_RESULT"),
                       full=full, backport=os.environ.get("CI_BACKPORT"), queue=os.environ.get("CI_QUEUE"))
            print(f"CI gate passed: {plan['mode']} plan")
            return
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        base = (event.get("pull_request", {}).get("base", {}).get("sha")
                if os.environ.get("GITHUB_EVENT_NAME") == "pull_request" else event.get("before"))
        plan = make_plan(changed_paths(base, os.environ.get("GITHUB_SHA")), full=full)
        if not full:
            plan = with_baseline(plan, base, os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GH_TOKEN"))
        validate_plan(plan)
        encoded = json.dumps(plan, separators=(",", ":"))
        print(json.dumps(plan, indent=2))
        with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
            output.write(f"mode={plan['mode']}\nplan={encoded}\n")
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as summary:
                summary.write(f"CI plan: **{plan['mode']}**. Schema-4 cases: {len(plan['schema4'])}; "
                              f"host cases: {len(plan['hosts'])}; work-role cases: {len(plan['legacy'])}.\n")
    except (KeyError, OSError, ValueError) as error:
        parser.exit(1, f"CI plan error: {error}\n")


if __name__ == "__main__":
    main()
