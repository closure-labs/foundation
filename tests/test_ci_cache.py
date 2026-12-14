"""Cache uploads stay outside required CI and use only a successful main push."""
from pathlib import Path
import unittest


WORKFLOWS = Path(__file__).resolve().parents[1] / ".github/workflows"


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
        self.assertIn("path:.#checks.x86_64-linux.home", workflow)
        self.assertIn("path:.#packages.x86_64-linux.role-cache", workflow)
        self.assertIn("path:.#packages.x86_64-linux.xinux-software-center", workflow)
        self.assertIn("pathsToPush: ${{ steps.build.outputs.paths }}", workflow)


if __name__ == "__main__":
    unittest.main()
