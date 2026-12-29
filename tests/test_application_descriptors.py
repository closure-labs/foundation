"""Evaluate application descriptors as small Den contributions without a Nixpkgs import."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ApplicationDescriptorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        expression = '''let
          loader = import ./modules/flake/features/_loader.nix {};
          app = import ./modules/profiles/composition/_application.nix;
          project = feature: let
            id = builtins.substring 5 (-1) feature.id;
            contribution = provider: (feature.configuration loader.current {
              foundationComposition.applications.${id} = { inherit provider; };
              lib.optional = condition: value: if condition then [value] else [];
              lib.mkIf = condition: value: if condition then value else [];
            }).foundation.nami;
          in {
            inherit (feature) dependencies metadata;
            selected = contribution feature.metadata.application.provider;
            host = contribution "host";
          };
          valid = args: (builtins.tryEval (app args)).success;
        in {
          apps = builtins.mapAttrs (_: feature:
            if feature.metadata ? application then project feature else null) loader.features;
          binary = project (app { name = "tool"; source = "formula"; });
          graphicalFormula = valid { name = "tool"; source = "formula"; graphical = true; };
          cliFlatpak = valid { name = "tool"; source = "flathub"; };
        }'''
        cls.data = json.loads(subprocess.check_output([
            "nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", "--expr", expression,
        ], cwd=ROOT, text=True))
        cls.apps = {key.removeprefix("apps/"): value for key, value in cls.data["apps"].items() if value}

    def test_apps_contribute_exactly_the_declared_source_unless_host_supplied(self):
        for name, feature in self.apps.items():
            with self.subTest(name=name):
                app = feature["metadata"]["application"]
                provider, source, attribute = app["declaration"].split(":")
                self.assertEqual(provider, app["provider"])
                self.assertEqual(source, app.get("input", app.get("remote")))
                self.assertEqual(attribute, app.get("attribute", app.get("id")))
                self.assertEqual(feature["dependencies"], ["providers/nami"])
                self.assertEqual(feature["selected"], {source: [attribute]})
                self.assertEqual(feature["host"], {source: []})
                self.assertNotIn("recipe", app)

    def test_nixpkgs_attributes_for_apps_and_binaries(self):
        for name, attribute, graphical in (
            ("bitwarden", "bitwarden-desktop", True),
            ("nextcloud", "nextcloud-client", True),
            ("obs", "obs-studio", True),
            ("chatgpt-desktop", "chatgpt", True),
            ("ghostty", "ghostty", True),
            ("element", "element-desktop", True),
            ("firefox", "firefox", True),
            ("jj", "jujutsu", False),
            ("ansible", "ansible", False),
        ):
            with self.subTest(name=name):
                feature = self.apps[name]
                self.assertEqual(feature["selected"], {"nixpkgs": [attribute]})
                self.assertEqual(feature["metadata"]["application"]["graphical"], graphical)

    def test_categories_keep_their_profile_ids(self):
        for name, category in (
            ("firefox", "Browsers"), ("ungoogled-chromium", "Browsers"),
            ("element", "Team chat"), ("lazygit", "Terminal tools"), ("lazyssh", "Terminal tools"),
        ):
            with self.subTest(name=name):
                package = self.apps[name]["metadata"]["package"]
                self.assertEqual((package["name"], package["category"]), (name, category))

    def test_fallbacks_are_specific_to_the_application_kind(self):
        self.assertEqual(self.data["binary"]["selected"], {"formula": ["tool"]})
        self.assertFalse(self.data["graphicalFormula"])
        self.assertFalse(self.data["cliFlatpak"])
        self.assertEqual(self.apps["flatseal"]["selected"], {"flathub": ["com.github.tchx84.Flatseal"]})
        self.assertEqual(self.apps["nami-gui"]["selected"], {"nami": ["nami-gui"]})


if __name__ == "__main__":
    unittest.main()
