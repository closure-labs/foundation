"""Cache uploads stay outside required CI and use only a successful main push."""
import io
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import ci_cache

GUI = "/nix/store/" + "a" * 32 + "-xinux-software-center-0.5.0"
YQ = "/nix/store/" + "b" * 32 + "-yq-go-4.53.2"


class CiCache(unittest.TestCase):
    def test_validation_uses_only_public_substitution(self):
        workflow = (WORKFLOWS / "check.yml").read_text()
        self.assertIn("extra-substituters", workflow)
        self.assertIn("extra-trusted-public-keys", workflow)
        self.assertNotIn("magic-nix-cache-action", workflow)
        self.assertNotIn("CACHIX_AUTH_TOKEN", workflow)
        self.assertNotIn("cachix-action", workflow)

    def test_publisher_builds_the_checked_main_revision(self):
        workflow = (WORKFLOWS / "cache.yml").read_text()
        self.assertIn("branches: [main]", workflow)
        self.assertIn("github.event.workflow_run.event == 'push'", workflow)
        self.assertIn("github.event.workflow_run.conclusion == 'success'", workflow)
        self.assertIn("github.event.workflow_run.head_repository.full_name == github.repository", workflow)
        self.assertIn("ref: ${{ github.event.workflow_run.head_sha }}", workflow)
        self.assertIn("environment: foundation-cache", workflow)
        self.assertIn("vars.FOUNDATION_CACHIX_CACHE != '' && vars.FOUNDATION_CACHIX_PUBLIC_KEY != ''", workflow)
        self.assertIn("FOUNDATION_CACHIX_SCOPE: ${{ vars.FOUNDATION_CACHIX_SCOPE }}", workflow)
        self.assertIn("run: python3 scripts/ci_cache.py", workflow)
        self.assertIn("if: steps.build.outputs.paths != ''", workflow)
        self.assertIn("pathsToPush: ${{ steps.build.outputs.paths }}", workflow)

    def test_pilot_builds_only_missing_roots_and_skips_warm_upload(self):
        pilot = ["path:.#packages.x86_64-linux.xinux-software-center.gui", "path:.#devShells.x86_64-linux.ci.yq"]
        for codes in ((0, 0), (1, 0), (0, 2), (1, 1)):
            with self.subTest(codes=codes), tempfile.TemporaryDirectory() as tmp:
                summary, output = Path(tmp) / "summary", Path(tmp) / "output"
                paths = [path for path, code in zip((GUI, YQ), codes) if code]
                roots = [root for root, code in zip(pilot, codes) if code]
                with patch.dict(os.environ, FOUNDATION_CACHIX_SCOPE="pilot", FOUNDATION_CACHIX_CACHE="sample",
                                GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(output)), \
                        patch.object(subprocess, "run", side_effect=[subprocess.CompletedProcess([], c) for c in codes]) as probe, \
                        patch.object(subprocess, "check_output", side_effect=[GUI, YQ, "\n".join(paths)]) as nix:
                    ci_cache.main()
                for i, path in enumerate((GUI, YQ)):
                    self.assertEqual(nix.call_args_list[i].args[0], ["nix", "eval", "--raw", "--no-update-lock-file",
                                                                   pilot[i] + ".outPath"])
                    self.assertEqual(probe.call_args_list[i].args[0], [
                        "nix", "store", "verify", "--store", "https://sample.cachix.org",
                        "--no-contents", "--sigs-needed", "1", path,
                    ])
                    self.assertIn(path, summary.read_text())
                if paths:
                    self.assertEqual(nix.call_args.args[0], [
                        "nix", "build", "--no-link", "--no-update-lock-file", "--print-out-paths", "--print-build-logs", *roots,
                    ])
                    self.assertEqual(output.read_text(), "paths=" + " ".join(paths) + "\n")
                else:
                    self.assertEqual(nix.call_count, 2)
                    self.assertFalse(output.exists())

    def test_existing_publishers_keep_all_three_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            roots = [GUI, YQ, "/nix/store/" + "c" * 32 + "-third"]
            summary, output = Path(tmp) / "summary", Path(tmp) / "output"
            with patch.dict(os.environ, FOUNDATION_CACHIX_SCOPE="", FOUNDATION_CACHIX_CACHE="sample",
                            GITHUB_STEP_SUMMARY=str(summary), GITHUB_OUTPUT=str(output)), \
                    patch.object(subprocess, "check_output", return_value="\n".join(roots)) as nix:
                ci_cache.main()
            self.assertEqual(nix.call_args.args[0][-3:], [
                "path:.#checks.x86_64-linux.home", "path:.#packages.x86_64-linux.role-cache",
                "path:.#packages.x86_64-linux.xinux-software-center",
            ])
            self.assertEqual(output.read_text(), "paths=" + " ".join(roots) + "\n")

    def test_unknown_scope_and_invalid_outputs_cannot_trigger_publication(self):
        with patch.object(subprocess, "check_output") as nix, self.assertRaises(ValueError):
            ci_cache.prepare("pilto", "sample", io.StringIO())
        nix.assert_not_called()
        for outputs in ([GUI, YQ], [GUI, YQ, GUI], [GUI, YQ, "paths=/tmp/unexpected"]):
            with patch.object(subprocess, "check_output", return_value="\n".join(outputs)), self.assertRaises(ValueError):
                ci_cache.prepare("full", "sample", io.StringIO())
        with patch.object(subprocess, "run", side_effect=[subprocess.CompletedProcess([], c) for c in (0, 4)]), \
                patch.object(subprocess, "check_output", side_effect=[GUI, YQ, GUI]), self.assertRaises(ValueError):
            ci_cache.prepare("pilot", "sample", io.StringIO())


if __name__ == "__main__":
    unittest.main()
