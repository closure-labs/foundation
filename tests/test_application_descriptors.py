"""The small pure descriptor helper preserves metadata and dependency ordering."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ApplicationDescriptorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        expression = f'''let
          loader = import {ROOT}/modules/flake/features/_loader.nix {{}};
        in builtins.mapAttrs (_: feature: if !(feature.metadata ? application) then null else {{
          descriptor = builtins.removeAttrs feature ["configuration"];
          module = builtins.isFunction (feature.configuration loader.current);
        }}) loader.features'''
        cls.features = json.loads(subprocess.check_output([
            "nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", "--expr", expression,
        ], text=True))

    def test_shared_channels_preserve_application_identity(self):
        for name, attribute, source, graphical in (
            ("bitwarden", "bitwarden-desktop", "nixpkgs-desktop", True),
            ("refine", "refine", "nixpkgs-desktop", True),
            ("impression", "impression", "nixpkgs-desktop", True),
            ("warehouse", "warehouse", "nixpkgs-desktop", True),
            ("nextcloud", "nextcloud-client", "nixpkgs-weekly", True),
            ("libreoffice", "libreoffice", "nixpkgs-weekly", True),
            ("thunderbird", "thunderbird", "nixpkgs", True),
            ("blender", "blender", "nixpkgs", True),
            ("obs", "obs-studio", "nixpkgs", True),
            ("ansible", "ansible", "nixpkgs", False),
        ):
            with self.subTest(name=name):
                feature = self.features[f"apps/{name}"]
                self.assertEqual(feature["descriptor"], {
                    "id": f"apps/{name}",
                    "metadata": {"application": {"attribute": attribute, "declaration": f"nix:{source}:{attribute}",
                                "graphical": graphical, "input": source, "provider": "nix"}},
                    "dependencies": [f"providers/{source}"] + (["providers/graphics"] if graphical else []),
                })
                self.assertTrue(feature["module"])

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
                feature = self.features[f"apps/{name}"]["descriptor"]
                package = feature["metadata"]["package"]
                self.assertEqual((package["name"], package["category"]), (name, category))
                app = feature["metadata"]["application"]
                self.assertEqual(app["provider"], "nix")
                self.assertEqual(app["input"], "nixpkgs-unstable")
                self.assertEqual(app["attribute"], attribute)
                self.assertEqual(app["declaration"], f"nix:nixpkgs-unstable:{attribute}")
                self.assertIn("providers/nixpkgs-unstable", feature["dependencies"])

    def test_package_id_can_differ_from_the_nix_attribute(self):
        jj = self.features["apps/jj"]["descriptor"]
        self.assertEqual(jj["metadata"]["package"]["name"], "jj")
        self.assertEqual(jj["metadata"]["application"]["declaration"], "nix:nixpkgs:jujutsu")
        self.assertEqual(jj["dependencies"], ["providers/nixpkgs"])

    def test_custom_recipes_remain_explicit(self):
        for name, recipe in {
            "chatgpt-desktop": "foundation-chatgpt-desktop",
            "element": "foundation-element",
            "firefox": "configured-firefox",
            "ghostty": "finite-ghostty",
        }.items():
            with self.subTest(name=name):
                feature = self.features[f"apps/{name}"]["descriptor"]
                self.assertEqual(feature["metadata"]["application"]["recipe"], recipe)


if __name__ == "__main__":
    unittest.main()
