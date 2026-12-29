"""CI selection and its merge gate must fail closed across events and failures."""
import importlib.util
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch, MagicMock

ROOT = Path(__file__).resolve().parents[1]
BASE = "a" * 40
spec = importlib.util.spec_from_file_location("ci_plan", ROOT / "scripts/ci_plan.py")
ci = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ci)


class CiPlanTests(unittest.TestCase):
    def focused(self, paths):
        return ci.make_plan(paths, baseline=BASE)

    def test_action_pin_diff_only_allows_same_major_pinned_updates(self):
        before = "      - uses: DeterminateSystems/determinate-nix-action@" + "a" * 40 + " # v3.23.2\n"
        after = before.replace("a" * 40, "b" * 40).replace("v3.23.2", "v3.24.0")
        self.assertTrue(ci.action_pin_update(before, after))
        for invalid in (before, after.replace("v3.24.0", "v4.0.0"),
                        after.replace("v3.24.0", "v3.22.0"),
                        after.replace("DeterminateSystems", "another-owner"),
                        after.replace("b" * 40, "main"),
                        after + "      run: echo changed\n", after.rstrip(),
                        after.replace("      - uses:", "    - uses:"),
                        after.replace(" # v3.24.0", "")):
            with self.subTest(invalid=invalid):
                self.assertFalse(ci.action_pin_update(before, invalid))

    def test_automation_plan_keeps_smoke_builds_and_strict_gate(self):
        with patch.object(ci, "action_pins_only", return_value=True):
            plan = self.focused([".github/workflows/check.yml"])
            self.assertEqual(plan["mode"], "automation")
            self.assertEqual(plan["checks"], ci.load_graph()["plans"]["automation"]["checks"])
            self.assertFalse(plan["contracts"] or plan["schema4"] or plan["hosts"] or plan["legacy"])
            ci.check_gate(plan, "success", "success")
            for fixtures, nix in (("failure", "success"), ("cancelled", "success"),
                                  ("success", "skipped"), ("success", "failure"), ("success", "cancelled")):
                with self.assertRaises(ValueError): ci.check_gate(plan, fixtures, nix)
            with self.assertRaises(ValueError): ci.check_gate(plan, "success", "success", full=True)
            with self.assertRaises(ValueError): ci.validate_plan({**plan, "checks": []})
            self.assertEqual(ci.make_plan(plan["paths"])["mode"], "full")
            self.assertEqual(ci.make_plan(plan["paths"], baseline=BASE, full=True)["mode"], "full")
            with patch.object(ci, "baseline_green", return_value=False):
                self.assertEqual(ci.with_baseline(plan, BASE, "owner/repo")["mode"], "full")

    def test_action_pin_git_evidence_rejects_mixed_changes_and_missing_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=CI fixture", "-c", "user.email=ci@example.invalid",
                    "-c", "commit.gpgsign=false", *args], cwd=root, text=True, stderr=subprocess.PIPE).strip()
            git("init")
            workflow = root / ".github/workflows/check.yml"
            workflow.parent.mkdir(parents=True)
            workflow.write_text("jobs:\n  check:\n    steps:\n      - uses: actions/checkout@" + "a" * 40 + " # v7.0.1\n")
            (root / "README.md").write_text("docs\n")
            git("add", "."); git("commit", "-m", "base")
            base = git("rev-parse", "HEAD")
            workflow.write_text(workflow.read_text().replace("a" * 40, "b" * 40).replace("v7.0.1", "v7.0.2"))
            (root / "README.md").write_text("updated docs\n")
            git("add", "."); git("commit", "-m", "pins")
            paths = [".github/workflows/check.yml", "README.md"]
            self.assertTrue(ci.action_pins_only(paths, base, cwd=root))
            graph = ci.load_graph()
            with patch.object(ci, "ROOT", root), patch.object(ci, "load_graph", return_value=graph):
                plan = ci.make_plan(paths, baseline=base)
                self.assertEqual(plan["mode"], "automation")
                ci.validate_plan(plan)
                ci.check_gate(plan, "success", "success")
            self.assertFalse(ci.action_pins_only(paths[:1], base, cwd=root))
            self.assertFalse(ci.action_pins_only(paths, "f" * 40, cwd=root))
            pin = git("rev-parse", "HEAD")
            (root / "flake.lock").write_text("{}")
            git("add", "."); git("commit", "-m", "runtime")
            self.assertFalse(ci.action_pins_only(paths, base, cwd=root))
            self.assertFalse(ci.action_pins_only(sorted(paths + ["flake.lock"]), base, cwd=root))
            git("reset", "--hard", pin)
            workflow.rename(workflow.with_name("renamed.yml"))
            git("add", "-A"); git("commit", "-m", "rename")
            paths = ci.changed_paths(base, git("rev-parse", "HEAD"), cwd=root)
            self.assertFalse(ci.action_pins_only(sorted(paths), base, cwd=root))


    def test_contract_edits_require_exact_regular_file_merge_diff(self):
        graph = ci.load_graph()
        with tempfile.TemporaryDirectory() as tmp, patch.object(ci, "ROOT", Path(tmp)):
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=CI fixture", "-c", "user.email=ci@example.invalid",
                    "-c", "commit.gpgsign=false", *args], cwd=tmp, text=True, stderr=subprocess.PIPE).strip()

            git("init")
            target = ci.ROOT / "tests/nix_package_policy_validation.py"
            target.parent.mkdir()
            target.write_text("before\n")
            manifest = ci.ROOT / ci.GRAPH_PATH
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps(graph))
            git("add", ".")
            git("commit", "-m", "base")
            base = git("rev-parse", "HEAD")
            paths = [target.relative_to(ci.ROOT).as_posix()]

            def merge():
                git("add", "-A")
                tree = git("write-tree")
                head = git("commit-tree", tree, "-p", base, "-m", "proposed")
                sha = git("commit-tree", tree, "-p", base, "-p", head, "-m", "merge")
                git("update-ref", "HEAD", sha)
                os.environ["GITHUB_SHA"] = sha

            with patch.dict(os.environ, GITHUB_EVENT_NAME="pull_request", GITHUB_BASE_REF="main",
                            GITHUB_REF="refs/pull/12/merge", GITHUB_REPOSITORY=ci.REPOSITORY):
                target.write_text("after\n")
                merge()
                with patch.object(ci, "baseline_green", return_value=True), patch.object(ci, "load_graph", return_value=graph):
                    plan = ci.with_baseline(ci.make_plan(paths), base, ci.REPOSITORY)
                self.assertEqual(plan["mode"], "automation")
                self.assertTrue(plan["contracts"])
                self.assertEqual(plan["checks"], graph["plans"]["automation"]["checks"])
                self.assertFalse(plan["schema4"] or plan["hosts"] or plan["legacy"])
                ci.check_gate(plan, "success", "success")
                with self.assertRaises(ValueError): ci.check_gate({**plan, "contracts": False}, "success", "success")
                with self.assertRaises(ValueError): ci.check_gate(plan, "success", "skipped")
                with patch.object(ci, "baseline_green", return_value=False):
                    self.assertEqual(ci.with_baseline(plan, base, ci.REPOSITORY)["mode"], "full")
                with patch.object(ci, "baseline_green", return_value=True), \
                        patch.object(ci, "load_graph", return_value={**graph, "changed": True}):
                    self.assertEqual(ci.with_baseline(plan, base, ci.REPOSITORY)["mode"], "full")
                for other in ("scripts/ci_plan.py", "tests/nix_checks.py", "tests/nix_matrix.py",
                              "tests/nix_host_validation.py", "tests/helper.nix", "README.md"):
                    self.assertEqual(ci.make_plan(paths + [other], baseline=base)["mode"], "full")
                for key, value in (("GITHUB_EVENT_NAME", "merge_group"), ("GITHUB_EVENT_NAME", "push"),
                                   ("GITHUB_BASE_REF", "release-1.0"), ("GITHUB_SHA", "f" * 40)):
                    with patch.dict(os.environ, {key: value}):
                        self.assertEqual(ci.make_plan(paths, baseline=base)["mode"], "full")
                        with self.assertRaises(ValueError): ci.check_gate(plan, "success", "success")
                # Never trust a shortened path list, even with an authentic base.
                (ci.ROOT / "flake.lock").write_text("{}")
                merge()
                with self.assertRaises(ValueError): ci.validate_plan(plan)
                (ci.ROOT / "flake.lock").unlink()
                target.chmod(0o755)
                merge()
                self.assertEqual(ci.make_plan(paths, baseline=base)["mode"], "full")
                target.unlink()
                target.symlink_to("other.py")
                merge()
                self.assertEqual(ci.make_plan(paths, baseline=base)["mode"], "full")
                target.unlink()
                merge()
                self.assertEqual(ci.make_plan(paths, baseline=base)["mode"], "full")
                target.with_name("nix_editor_validation.py").write_text("before\n")
                merge()
                self.assertEqual(ci.make_plan(ci.changed_paths(base, git("rev-parse", "HEAD")), baseline=base)["mode"], "full")

    def test_missing_proof_unknown_ownership_and_events_are_full(self):
        for paths in (None, [], ["README.md"], ["modules/apps/ghostty/_feature.nix"]):
            self.assertEqual(ci.make_plan(paths)["mode"], "full")
        for path in ("flake.nix", "flake.lock", ".tack/pins.toml", ".tack/pins.lock.json", "docs/ARCHITECTURE.md", "scripts/ci_plan.py", "new.nix", "modules/apps/new/_home.nix"):
            self.assertEqual(self.focused([path])["mode"], "full")
        for event in ("workflow_dispatch", "merge_group", "workflow_call", "unknown"):
            self.assertTrue(ci.requires_full(event, "refs/heads/main"))
        self.assertTrue(ci.requires_full("push", "refs/tags/v1"))
        self.assertTrue(ci.requires_full("push", "refs/heads/release-0.8"))
        self.assertTrue(ci.requires_full("pull_request", "", True))
        self.assertFalse(ci.requires_full("pull_request", ""))

    def test_docs_require_proof_and_graph(self):
        plan = self.focused(["README.md", "docs/CI.md"])
        self.assertEqual(plan["mode"], "docs")
        self.assertFalse(plan["checks"] or plan["schema4"] or plan["hosts"] or plan["legacy"])
        ci.validate_plan(plan)

    def test_transitive_shared_application_selection_and_schema_rejection(self):
        graph = ci.load_graph()
        self.assertIn("apps/ghostty", ci.closure(graph, 4, ["roles/developer"]))
        self.assertIn("apps/ghostty", ci.closure(graph, 4, ["roles/support"]))
        with self.assertRaisesRegex(ValueError, "expected schema 4"):
            ci.closure(graph, 2, ["apps/gradia"])
        self.assertIn("providers/nami", ci.closure(graph, 4, ["apps/gradia"]))
        plan = self.focused(["modules/apps/ghostty/_feature.nix"])
        self.assertEqual(set(plan["schema4"]), {"capabilities", "dell-mixed", "all"})
        self.assertIn("profile-generation", plan["checks"])
        self.assertIn("nami-profiles", plan["checks"])
        self.assertIn("workstation", plan["hosts"])
        self.assertEqual(set(plan["legacy"]), set(ci.LEGACY))

    def test_nami_profile_check_covers_every_application_and_shared_renderer(self):
        graph = ci.load_graph()
        check = graph["checks"]["nami-profiles"]
        covered = ci.closure(graph, check["schema"], check["roots"])
        self.assertTrue({name for name in graph["features"] if name.startswith("apps/")} <= covered)
        for path in ("modules/apps/chatgpt-desktop/_feature.nix",
                     "modules/apps/jj/_feature.nix",
                     "modules/providers/nami/_render.nix",
                     "modules/providers/graphics/_system.nix"):
            with self.subTest(path=path):
                plan = self.focused([path])
                self.assertEqual(plan["mode"], "focused")
                self.assertIn("nami-profiles", plan["checks"])

    def test_shared_policy_root_and_constructor_edits_keep_contracts(self):
        for path in ("modules/providers/nami/_home.nix",
                     "modules/providers/nixpkgs/_policy.nix",
                     "modules/providers/nixpkgs/_package-sets.nix",
                     "modules/home/construction/_config-root.nix",
                     "modules/home/construction/_module.nix",
                     "modules/flake/exports/_api.nix",
                     "modules/hosts/os/bluefin/_home.nix"):
            with self.subTest(path=path):
                plan = self.focused([path])
                self.assertEqual(plan["mode"], "focused")
                self.assertTrue(plan["contracts"])
                ci.validate_plan(plan)
                ci.check_gate(plan, "success", "success")
                with self.assertRaises(ValueError):
                    ci.validate_plan({**plan, "contracts": False})

    def test_unrelated_focused_and_documentation_plans_stay_short(self):
        for paths in (["modules/apps/ghostty/_feature.nix"], ["README.md"]):
            with self.subTest(paths=paths):
                self.assertFalse(self.focused(paths)["contracts"])
        combined = self.focused(["README.md", "modules/providers/nixpkgs/_policy.nix"])
        self.assertTrue(combined["contracts"])

    def test_assets_and_changed_file_unions(self):
        paths = ["modules/capabilities/devops/_assets/rootfs/usr/share/finite/zsh/aliases.zsh",
                 "modules/hosts/camera/ipu7/_policy.conf"]
        union = self.focused(paths)
        for group in ("schema4", "hosts", "legacy", "checks"):
            self.assertEqual(set(union[group]), set().union(*(self.focused([p])[group] for p in paths)))

    def test_graph_must_be_unchanged_validated_and_have_exact_green_base(self):
        plan = ci.make_plan(["README.md"])
        graph = ci.load_graph()
        with patch.object(ci, "baseline_green", return_value=False):
            self.assertEqual(ci.with_baseline(plan, BASE, "owner/repo")["mode"], "full")
        with patch.object(ci, "baseline_green", return_value=True), \
                patch.object(ci, "load_graph", return_value=graph), \
                patch.object(ci.subprocess, "check_output", return_value=json.dumps(graph)):
            self.assertEqual(ci.with_baseline(plan, BASE, "owner/repo")["mode"], "docs")
        for failure in (ValueError("stale"), OSError("missing")):
            with patch.object(ci, "baseline_green", return_value=True), patch.object(ci, "load_graph", side_effect=failure):
                self.assertEqual(ci.with_baseline(plan, BASE, "owner/repo")["mode"], "full")
        with patch.object(ci, "baseline_green", return_value=True), patch.object(ci, "load_graph", return_value=graph), \
                patch.object(ci.subprocess, "check_output", return_value='{}'):
            self.assertEqual(ci.with_baseline(plan, BASE, "owner/repo")["mode"], "full")

    def test_stale_and_unsupported_manifests(self):
        graph = ci.load_graph(validate_sources=True)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "graph.json"
            for schema in (True, 2):
                path.write_text(json.dumps({**graph, "schema": schema}))
                with self.assertRaises(ValueError): ci.load_graph(path)
            stale = json.loads(json.dumps(graph))
            stale["features"]["apps/ghostty"]["files"].append("modules/apps/ghostty/_deleted.nix")
            path.write_text(json.dumps(stale))
            with self.assertRaisesRegex(ValueError, "Stale"): ci.load_graph(path, validate_sources=True)
            for dependencies in (["missing"], ["apps/ghostty"]):
                stale["features"]["apps/ghostty"]["dependencies"] = dependencies
                path.write_text(json.dumps(stale))
                with self.assertRaises(ValueError): ci.load_graph(path)

    def test_strict_gate_and_tampered_selections(self):
        plans = [self.focused(["README.md"]), self.focused(["modules/apps/ghostty/_feature.nix"]), ci.make_plan(None)]
        for plan in plans:
            expected = "skipped" if plan["mode"] == "docs" else "success"
            ci.check_gate(plan, "success", expected)
            for fixtures, nix in (("failure",expected),("cancelled",expected),("skipped",expected),("success","failure")):
                with self.assertRaises(ValueError): ci.check_gate(plan, fixtures, nix)
            if plan["mode"] != "full":
                with self.assertRaises(ValueError): ci.check_gate(plan, "success", expected, full=True)
        original = plans[1]
        for key,value in (("schema4",[]),("checks",[]),("baseline",None),("graph","bad"),("extra",True),("schema",True)):
            with self.assertRaises(ValueError): ci.validate_plan({**original,key:value})

    def test_full_case_set_and_invalid_paths(self):
        import nix_schema4_validation,nix_host_validation,nix_legacy_validation
        for group,mod in (("schema4",nix_schema4_validation),("hosts",nix_host_validation),("legacy",nix_legacy_validation)):
            self.assertEqual(ci.make_plan(None)[group], list(mod.cases()))
        self.assertTrue({"generic", "finite-reference", "silverblue-desktop", "bazzite-desktop", "bazzite-hybrid"}.issubset(ci.HOSTS))
        for paths in (["../x"],["/x"],[None],"x"):
            with self.assertRaises(ValueError): ci.make_plan(paths)

    def test_base_proof_must_match_sha_app_and_success(self):
        valid = {"name": "CI gate", "head_sha": BASE, "status": "completed", "conclusion": "success", "app": {"id": 15368}}
        variants = [valid, {**valid, "name": "Fixtures and workflows"}, {**valid, "head_sha": "b" * 40},
                    {**valid, "status": "in_progress"}, {**valid, "conclusion": "failure"}, {**valid, "app": {"id": 1}}]
        for index, check in enumerate(variants):
            response = MagicMock()
            response.__enter__.return_value.read.return_value = json.dumps({"check_runs": [check]}).encode()
            with self.subTest(check=check), patch.object(ci.urllib.request, "urlopen", return_value=response):
                self.assertEqual(ci.baseline_green("owner/repo", BASE), index == 0)
        with patch.object(ci.urllib.request, "urlopen", side_effect=OSError("offline")):
            self.assertFalse(ci.baseline_green("owner/repo", BASE))
        with patch.object(ci.urllib.request, "urlopen") as request:
            self.assertFalse(ci.baseline_green("../invalid", BASE))
            self.assertFalse(ci.baseline_green("owner/repo", "HEAD"))
            request.assert_not_called()

    def test_rename_from_runtime_to_docs_keeps_the_runtime_path(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            def git(*args):
                return subprocess.check_output(["git", "-c", "user.name=CI fixture", "-c", "user.email=ci@example.invalid",
                                                "-c", "commit.gpgsign=false", *args], cwd=root, text=True, stderr=subprocess.PIPE).strip()
            git("init")
            (root / "runtime.nix").write_text("{}\n")
            git("add", ".")
            git("commit", "-m", "base")
            base = git("rev-parse", "HEAD")
            (root / "runtime.nix").rename(root / "README.md")
            git("add", "-A")
            git("commit", "-m", "rename")
            head = git("rev-parse", "HEAD")
            self.assertEqual(ci.changed_paths(base, head, cwd=root), ["README.md", "runtime.nix"])
            self.assertEqual(ci.make_plan(ci.changed_paths(base, head, cwd=root))["mode"], "full")


class QueueProofTests(unittest.TestCase):
    def setUp(self):
        repository = {"full_name": ci.REPOSITORY}
        self.workflow = {"id": 30, "path": ci.WORKFLOW_PATH, "state": "active"}
        self.latest = {"id": 40, "run_number": 90, "run_attempt": 2}
        self.run = {
            **self.latest, "workflow_id": 30, "event": "merge_group", "path": ci.WORKFLOW_PATH,
            "head_sha": BASE, "head_branch": f"gh-readonly-queue/main/pr-9-{BASE}",
            "repository": repository, "head_repository": repository,
            "status": "completed", "conclusion": "success",
        }
        self.jobs = [
            {"name": name, "head_sha": BASE, "run_id": 40, "run_attempt": 2,
             "status": "completed", "conclusion": "success",
             "steps": [{"name": step, "status": "completed", "conclusion": "success"}]}
            for name, step in ci.PROOF_JOBS.items()
        ]
        self.query = f"workflows/30/runs?event=merge_group&head_sha={BASE}&per_page=10"

    def responses(self, **changes):
        return {
            "workflows/check.yml": self.workflow,
            self.query: {"total_count": 1, "workflow_runs": [self.latest]},
            "runs/40": self.run,
            "runs/40/attempts/2/jobs?per_page=100": {"total_count": 3, "jobs": self.jobs},
            **changes,
        }

    def test_proof_reuses_only_the_latest_complete_attempt(self):
        data = self.responses(**{
            self.query: {"total_count": 2, "workflow_runs": [
                {"id": 39, "run_number": 89, "run_attempt": 8, "conclusion": "success"}, self.latest]},
        })
        api = MagicMock(side_effect=data.__getitem__)
        self.assertEqual(ci.merge_queue_proof(BASE, api), {"runId": 40, "runAttempt": 2})
        self.assertEqual(api.call_count, 6)
        data["runs/40"] = {**self.run, "conclusion": "failure"}
        with self.assertRaises(ValueError):
            ci.merge_queue_proof(BASE, data.__getitem__)

    def test_noncanonical_failed_or_stale_runs_are_rejected(self):
        for changes in (
            {"workflow_id": 31}, {"path": ".github/workflows/release.yml"}, {"event": "pull_request"},
            {"head_sha": "b" * 40}, {"head_branch": "main"},
            {"head_branch": f"gh-readonly-queue/release-1.0/pr-9-{BASE}"},
            {"repository": {"full_name": "someone/foundation"}},
            {"head_repository": {"full_name": "someone/foundation"}},
            {"run_attempt": 3}, {"status": "in_progress"}, {"conclusion": "skipped"},
        ):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ci.merge_queue_proof(BASE, self.responses(**{"runs/40": {**self.run, **changes}}).__getitem__)

    def test_incomplete_inventory_skipped_build_or_wrong_job_attempt_are_rejected(self):
        job_request = "runs/40/attempts/2/jobs?per_page=100"
        for inventory in (
            {"total_count": 4, "jobs": self.jobs}, {"total_count": 2, "jobs": self.jobs[:-1]},
            {"total_count": 4, "jobs": self.jobs + [self.jobs[-1]]},
        ):
            with self.subTest(inventory=inventory), self.assertRaises(ValueError):
                ci.merge_queue_proof(BASE, self.responses(**{job_request: inventory}).__getitem__)
        for changes in ({"run_id": 39}, {"run_attempt": 1}, {"head_sha": "b" * 40},
                        {"conclusion": "skipped"}, {"steps": []}):
            jobs = list(self.jobs)
            jobs[1] = {**jobs[1], **changes}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ci.merge_queue_proof(BASE, self.responses(**{job_request: {"total_count": 3, "jobs": jobs}}).__getitem__)

    def test_rerun_started_during_lookup_rejects_prior_success(self):
        for endpoint in ("runs/40", self.query):
            with self.subTest(endpoint=endpoint):
                data = self.responses()
                first = copy.deepcopy(data[endpoint])
                if endpoint == self.query:
                    data[endpoint]["workflow_runs"] = [{**self.latest, "run_attempt": 3}]
                else:
                    data[endpoint] = {**self.run, "run_attempt": 3}
                before = iter([first, data[endpoint]])

                def api(path):
                    return next(before) if path == endpoint else data[path]

                with self.assertRaises(ValueError):
                    ci.merge_queue_proof(BASE, api)

    def test_early_proof_is_only_for_an_ordinary_exact_main_push(self):
        env = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": ci.MAIN_REF,
               "GITHUB_REPOSITORY": ci.REPOSITORY, "GITHUB_SHA": BASE,
               "GITHUB_WORKFLOW_REF": f"{ci.REPOSITORY}/{ci.WORKFLOW_PATH}@{ci.MAIN_REF}",
               "CI_FULL": "false", "GH_TOKEN": "fixture"}
        for changes in ({"GITHUB_EVENT_NAME": "merge_group"}, {"GITHUB_EVENT_NAME": "pull_request"},
                        {"GITHUB_EVENT_NAME": "workflow_dispatch"}, {"GITHUB_REF": "refs/heads/release-1.0"},
                        {"GITHUB_WORKFLOW_REF": "other"}, {"GITHUB_REPOSITORY": "fork/foundation"},
                        {"CI_FULL": "true"}, {"GH_TOKEN": ""}, {"GITHUB_SHA": "b" * 40}):
            with self.subTest(changes=changes), patch.object(ci.subprocess, "check_output", return_value=BASE), \
                    patch.object(ci, "merge_queue_proof") as proof:
                self.assertIsNone(ci.verified_queue({**env, **changes}))
                proof.assert_not_called()
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()), \
                patch.object(ci.subprocess, "check_output", return_value=BASE):
            output, summary = Path(tmp) / "output", Path(tmp) / "summary"
            env.update(GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
            with patch.object(ci, "actions_json", side_effect=OSError):
                ci.report_queue_proof(env)
            self.assertFalse(output.exists())
            self.assertIn("Running normal checks", summary.read_text())
            with patch.object(ci, "actions_json", side_effect=lambda ep, _: self.responses()[ep]):
                ci.report_queue_proof(env)
            key, receipt = output.read_text().strip().split("=", 1)
            self.assertEqual(key, "proof")
            self.assertEqual(json.loads(receipt), {"target": BASE, "runId": 40, "runAttempt": 2})
            self.assertIn("/actions/runs/40/attempts/2", summary.read_text())
            with patch.dict(os.environ, env), patch.object(ci, "actions_json", side_effect=lambda ep, _: self.responses()[ep]):
                ci.check_gate(ci.make_plan(None), "success", "skipped", queue=receipt)

    def test_queue_gate_requires_the_same_current_run_and_attempt(self):
        proof = {"target": BASE, "runId": 40, "runAttempt": 2}
        receipt = json.dumps(proof, separators=(",", ":"))
        plan = ci.make_plan(None)
        for current in (None, {**proof, "target": "b" * 40}, {**proof, "runId": 41}, {**proof, "runAttempt": 3}):
            with self.subTest(current=current), patch.object(ci, "verified_queue", return_value=current), self.assertRaises(ValueError):
                ci.check_gate(plan, "success", "skipped", queue=receipt)
        with patch.object(ci, "verified_queue", return_value=proof):
            for changes in ({"fixtures": "failure"}, {"nix": "success"}, {"nix": "failure"},
                            {"plan": ci.make_plan(["README.md"], baseline=BASE)}, {"full": True},
                            {"backport": receipt}, {"queue": ""}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    ci.check_gate(**{"plan": plan, "fixtures": "success", "nix": "skipped", "queue": receipt, **changes})

    def test_workflow_orders_proof_before_setup_and_keeps_push_boundary(self):
        workflow = (ROOT / ci.WORKFLOW_PATH).read_text()
        fixture, rest = workflow.split("  nix:\n", 1)
        nix, gate = rest.split("  gate:\n", 1)
        self.assertLess(fixture.index("scripts/ci_plan.py queue-proof"), fixture.index("determinate-nix-action"))
        self.assertEqual(fixture.count("steps.backport.outputs.proof == '' && steps.queue-proof.outputs.proof == ''"), 2)
        self.assertIn("steps.queue-proof.outputs.proof != ''", fixture)
        self.assertIn(ci.QUEUE_STEP, fixture)
        self.assertIn(ci.FULL_MAIN_STEP, fixture)
        self.assertIn("foundation-main-push-${{ github.run_attempt }}", fixture)
        self.assertIn("needs.fixtures.outputs.queue == ''", nix)
        self.assertIn("CI_QUEUE: ${{ needs.fixtures.outputs.queue }}", gate)
        self.assertIn("needs.fixtures.outputs.queue != ''", gate)

    def main_responses(self, build="success"):
        main = {**self.latest, "id": 51, "run_number": 97}
        jobs = copy.deepcopy(self.jobs)
        for job in jobs:
            job["run_id"] = 51
        jobs[1]["steps"][0]["conclusion"] = build
        jobs[1]["steps"].append({"name": "Reuse full validation from the main merge queue",
                                 "status": "completed", "conclusion": "success"})
        return {
            **self.responses(),
            f"workflows/30/runs?event=push&branch=main&head_sha={BASE}&per_page=10":
                {"total_count": 1, "workflow_runs": [main]},
            "runs/51": {**self.run, **main, "event": "push", "head_branch": "main"},
            "runs/51/attempts/2/jobs?per_page=100": {"total_count": 3, "jobs": jobs},
        }

    def early_main_responses(self, delegated=True):
        data = self.main_responses()
        fixtures, nix, gate = data["runs/51/attempts/2/jobs?per_page=100"]["jobs"]
        fixtures["steps"] += [{"name": name, "status": "completed", "conclusion": "success"}
                              for name in (ci.QUEUE_STEP, ci.FULL_MAIN_STEP)]
        nix["steps"].pop()  # Only the old workflow had a proof step in this job.
        if delegated:
            fixtures["steps"][0]["conclusion"] = "skipped"
            nix.update(conclusion="skipped", steps=None)
        return data

    def test_backport_can_verify_early_delegation_or_a_full_local_build(self):
        for delegated in (True, False):
            data = self.early_main_responses(delegated)
            proof = {"runId": 51, "runAttempt": 2}
            if delegated:
                proof["queue"] = {"runId": 40, "runAttempt": 2}
            self.assertEqual(ci.full_ci_proof(BASE, data.__getitem__, main=True), proof)
        data["runs/51/attempts/2/jobs?per_page=100"]["jobs"][0]["steps"][-1]["conclusion"] = "skipped"
        with self.assertRaises(ValueError):
            ci.full_ci_proof(BASE, data.__getitem__, main=True)

    def test_backport_rejects_unproven_skips_or_incomplete_main_runs(self):
        for index, changes in ((0, {"conclusion": "failure"}), (1, {"conclusion": "success"}),
                               (1, {"run_attempt": 1}), (1, {"head_sha": "b" * 40}), (2, {"conclusion": "failure"})):
            data = self.early_main_responses()
            data["runs/51/attempts/2/jobs?per_page=100"]["jobs"][index].update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ci.full_ci_proof(BASE, data.__getitem__, main=True)
        for index in (0, 1, 2):
            data = self.early_main_responses()
            data["runs/51/attempts/2/jobs?per_page=100"]["jobs"][0]["steps"][index]["conclusion"] = "failure"
            with self.assertRaises(ValueError):
                ci.full_ci_proof(BASE, data.__getitem__, main=True)
        data = self.early_main_responses()
        data["runs/40"]["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            ci.full_ci_proof(BASE, data.__getitem__, main=True)

    def test_full_main_build_or_rechecked_queue_proof(self):
        for outcome in ("success", "skipped"):
            data = self.main_responses(outcome)
            expected = {"runId": 51, "runAttempt": 2}
            if outcome == "skipped":
                expected["queue"] = {"runId": 40, "runAttempt": 2}
            self.assertEqual(ci.full_ci_proof(BASE, data.__getitem__, main=True), expected)
        data["runs/40"]["conclusion"] = "failure"
        with self.assertRaises(ValueError):
            ci.full_ci_proof(BASE, data.__getitem__, main=True)

    def test_focused_main_or_missing_build_is_insufficient(self):
        for build, full in (("success", "skipped"), ("skipped", "skipped"), ("failure", "success")):
            data = self.main_responses(build)
            steps = data["runs/51/attempts/2/jobs?per_page=100"]["jobs"][1]["steps"]
            steps[1]["conclusion"] = full
            with self.assertRaises(ValueError):
                ci.full_ci_proof(BASE, data.__getitem__, main=True)
        for changed in ({"head_branch": "release-0.6"}, {"event": "pull_request"}, {"run_attempt": 3},
                        {"head_repository": {"full_name": "fork/foundation"}}, {"conclusion": "failure"}):
            data = self.main_responses()
            data["runs/51"].update(changed)
            with self.assertRaises(ValueError):
                ci.full_ci_proof(BASE, data.__getitem__, main=True)


class BackportTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.git("init")
        (self.root / "CHANGELOG.md").write_text("Main notes")
        (self.root / "flake.lock").write_text("{}")
        self.main = self.commit()
        self.git("update-ref", "refs/remotes/origin/main", self.main)
        self.env = {"GITHUB_EVENT_NAME": "push", "GITHUB_REF": "refs/heads/release-0.6",
                    "GITHUB_SHA": self.main, "GITHUB_REPOSITORY": ci.REPOSITORY,
                    "GH_TOKEN": "fixture", "CI_FULL": "false"}

    def git(self, *args):
        return subprocess.check_output(["git", "-c", "user.name=CI", "-c", "user.email=ci@example.invalid",
                                        "-c", "commit.gpgsign=false", *args], cwd=self.root,
                                       stderr=subprocess.PIPE, text=True).strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "--allow-empty", "-m", "fixture")
        return self.git("rev-parse", "HEAD")

    def test_exact_commit_cherry_pick_and_only_regular_changelog_can_match(self):
        self.assertEqual(ci.matching_main(self.main, self.root), self.main)
        self.assertEqual(ci.matching_main(self.commit(), self.root), self.main)
        log = self.root / "CHANGELOG.md"
        log.write_text("Maintenance notes")
        self.assertEqual(ci.matching_main(self.commit(), self.root), self.main)
        log.chmod(0o755)
        with self.assertRaises(ValueError):
            ci.matching_main(self.commit(), self.root)
        log.unlink()
        log.symlink_to("flake.lock")
        with self.assertRaises(ValueError):
            ci.matching_main(self.commit(), self.root)

    def test_changed_files_and_wrong_checkout_cannot_reuse(self):
        for name in ("flake.lock", "README.md", ".tack/pins.lock.json", ".github/workflows/check.yml",
                     "modules/nested/test.nix", "tests/ci.sh"):
            with self.subTest(name=name):
                path = self.root / name
                path.parent.mkdir(exist_ok=True, parents=True)
                path.write_text("changed")
                with self.assertRaises(ValueError):
                    ci.matching_main(self.commit(), self.root)
                with self.assertRaises(ValueError):
                    ci.matching_main(self.main, self.root)
                self.git("restore", "--source", self.main, "--staged", "--worktree", "--", name)

    def test_newest_equivalent_main_only_no_older_green_fallback(self):
        newest = self.commit()
        self.git("update-ref", "refs/remotes/origin/main", newest)
        self.env["GITHUB_SHA"] = self.commit()
        with patch.object(ci, "full_ci_proof", side_effect=ValueError) as lookup, self.assertRaises(ValueError):
            ci.backport_proof(self.environment(), None, self.root)
        lookup.assert_called_once_with(newest, None, main=True)

    def environment(self, **updates):
        env = {**self.env, **updates}
        env["GITHUB_WORKFLOW_REF"] = f"{ci.REPOSITORY}/{ci.WORKFLOW_PATH}@{env['GITHUB_REF']}"
        return env

    def test_release_push_and_same_repository_pr_only(self):
        pr = dict(GITHUB_EVENT_NAME="pull_request", GITHUB_BASE_REF="release-0.6",
                  GITHUB_REF="refs/pull/3/merge", CI_HEAD_REPO=ci.REPOSITORY)
        with patch.object(ci, "full_ci_proof", return_value={"runId": 2, "runAttempt": 1}) as lookup:
            for env in (self.environment(), self.environment(**pr)):
                self.assertEqual(ci.backport_proof(env, None, self.root)["branch"], "release-0.6")
            lookup.reset_mock()
            for changes in ({"CI_FULL": "true"}, {"GITHUB_REF": "refs/heads/main"},
                            {"GITHUB_REF": "refs/heads/release-01.2"}, {"GITHUB_REF": "refs/tags/v0.6.1"},
                            {"GITHUB_EVENT_NAME": "workflow_dispatch"}, {"GITHUB_EVENT_NAME": "merge_group"},
                            {"GITHUB_REPOSITORY": "fork/foundation"}, {**pr, "CI_HEAD_REPO": "fork/foundation"},
                            {**pr, "GITHUB_BASE_REF": "main"}):
                with self.subTest(changes=changes), self.assertRaises(ValueError):
                    ci.backport_proof(self.environment(**changes), None, self.root)
            with self.assertRaises(ValueError):
                ci.backport_proof({**self.environment(), "GITHUB_WORKFLOW_REF": "other"}, None, self.root)
            lookup.assert_not_called()

    def test_no_reuse_on_outage_or_failed_release_metadata(self):
        path = self.root / "output"
        env = self.environment(GITHUB_OUTPUT=str(path))
        with patch.object(ci, "backport_proof", side_effect=OSError):
            ci.report_backport(env)
        self.assertFalse(path.exists())
        with patch.object(ci, "verified_backport", return_value={"branch": "release-9.9"}), \
                patch.object(ci.subprocess, "run", side_effect=subprocess.CalledProcessError(1, [])) as run, \
                self.assertRaises(subprocess.CalledProcessError):
            ci.report_backport(env)
        self.assertEqual(run.call_args.args[0][1:], ["scripts/release.py", "--check", "--branch", "release-9.9"])
        self.assertNotIn("GH_TOKEN", run.call_args.kwargs["env"])
        self.assertFalse(path.exists())

    def test_release_receipt_links_both_producers_and_reaches_gate(self):
        proof = {"branch": "release-0.6", "target": self.main, "main": self.main,
                 "runId": 51, "runAttempt": 2, "queue": {"runId": 40, "runAttempt": 1}}
        output, summary = self.root / "output", self.root / "summary"
        env = self.environment(GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
        with patch.object(ci, "verified_backport", return_value=proof), \
                patch.object(ci.subprocess, "run") as run, contextlib.redirect_stdout(io.StringIO()):
            ci.report_backport(env)
            run.assert_called_once()
            self.assertEqual(run.call_args.args[0][1:], ["scripts/release.py", "--check", "--branch", "release-0.6"])
            key, receipt = output.read_text().strip().split("=", 1)
            self.assertEqual(key, "proof")
            self.assertEqual(json.loads(receipt), proof)
            self.assertIn("/runs/51/attempts/2", summary.read_text())
            self.assertIn("/runs/40/attempts/1", summary.read_text())
            ci.check_gate(ci.make_plan(None), "success", "skipped", full=True, backport=receipt)

    def test_gate_requires_same_attempt_and_successful_release_checks(self):
        plan = ci.make_plan(None)
        proof = {"branch": "release-0.6", "target": self.main, "main": self.main, "runId": 1, "runAttempt": 2}
        receipt = json.dumps(proof, separators=(",", ":"))
        with patch.object(ci, "verified_backport", return_value=proof) as check:
            ci.check_gate(plan, "success", "skipped", full=True, backport=receipt)
            for fixtures, nix in (("failure", "skipped"), ("skipped", "skipped"), ("success", "failure"),
                                  ("success", "cancelled")):
                with self.assertRaises(ValueError):
                    ci.check_gate(plan, fixtures, nix, backport=receipt)
            for other in (None, {**proof, "runAttempt": 3}, {**proof, "target": BASE}):
                check.return_value = other
                with self.assertRaises(ValueError):
                    ci.check_gate(plan, "success", "skipped", backport=receipt)
        with self.assertRaises(ValueError):
            ci.check_gate(plan, "success", "skipped", full=True)


if __name__ == "__main__":
    unittest.main()
