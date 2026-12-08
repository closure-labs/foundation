"""The small pure descriptor helper preserves metadata and dependency ordering."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


def evaluate(expression):
    return json.loads(subprocess.check_output([
        "nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", "--expr", expression,
    ], text=True))


class ApplicationDescriptorTests(unittest.TestCase):
    def test_shared_channels_preserve_application_identity(self):
        for name, attribute, source in (
            ("bitwarden", "bitwarden-desktop", "nixpkgs-weekly"),
            ("nextcloud", "nextcloud-client", "nixpkgs-weekly"),
            ("libreoffice", "libreoffice", "nixpkgs-weekly"),
            ("thunderbird", "thunderbird", "nixpkgs"),
        ):
            with self.subTest(name=name):
                descriptor = evaluate(f'builtins.removeAttrs (import {ROOT}/modules/apps/{name}/_feature.nix) ["configuration"]')
                self.assertEqual(descriptor, {
                    "id": f"apps/{name}",
                    "metadata": {"application": {"attribute": attribute, "declaration": f"nix:{source}:{attribute}",
                                "graphical": True, "input": source, "provider": "nix"}},
                    "dependencies": [f"providers/{source}", "providers/graphics"],
                    "schemaDependencies": {},
                })
                function = evaluate(f'builtins.isFunction ((import {ROOT}/modules/apps/{name}/_feature.nix).configuration 3)')
                self.assertTrue(function)

    def test_categorized_apps_still_share_the_unstable_provider(self):
        apps = {
            "firefox": ("firefox", "Browsers"),
            "ungoogled-chromium": ("ungoogled-chromium", "Browsers"),
            "element": ("element-desktop", "Team chat"),
            "lazygit": ("lazygit", "Terminal tools"),
            "lazyssh": ("lazyssh", "Terminal tools"),
        }
        for name, (attribute, category) in apps.items():
            with self.subTest(name=name):
                feature = evaluate(f'builtins.removeAttrs (import {ROOT}/modules/apps/{name}/_feature.nix) ["configuration"]')
                package = feature["metadata"]["package"]
                self.assertEqual((package["name"], package["category"]), (name, category))
                app = feature["metadata"]["application"]
                self.assertEqual(app["provider"], "nix")
                self.assertEqual(app["input"], "nixpkgs-unstable")
                self.assertEqual(app["attribute"], attribute)
                self.assertEqual(app["declaration"], f"nix:nixpkgs-unstable:{attribute}")
                self.assertIn("providers/nixpkgs-unstable", feature["dependencies"])

    def test_non_graphical_helper_does_not_add_graphics_dependency(self):
        result = evaluate(f'''builtins.removeAttrs (import {ROOT}/modules/profiles/composition/_nix-application-feature.nix {{
            name = "fixture"; input = "nixpkgs"; attribute = "hello";
        }}) ["configuration"]''')
        self.assertEqual(result["dependencies"], ["providers/nixpkgs"])
        self.assertFalse(result["metadata"]["application"]["graphical"])

    def test_custom_recipes_remain_explicit(self):
        recipes = evaluate(f'''builtins.mapAttrs (_: feature: feature.metadata.application.recipe) {{
            chatgpt = import {ROOT}/modules/apps/chatgpt-desktop/_feature.nix;
            element = import {ROOT}/modules/apps/element/_feature.nix;
            firefox = import {ROOT}/modules/apps/firefox/_feature.nix;
            ghostty = import {ROOT}/modules/apps/ghostty/_feature.nix;
        }}''')
        self.assertEqual(recipes, {
            "chatgpt": "foundation-chatgpt-desktop",
            "element": "foundation-element",
            "firefox": "configured-firefox",
            "ghostty": "finite-ghostty",
        })


if __name__ == "__main__":
    unittest.main()
