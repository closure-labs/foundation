"""Executable schema-4 contract, isolated from production readers and writers."""
import json
import unittest

from test_home import ROOT, home
from test_profile_classification import evaluate
from test_profile_validation import profile


def draft(**changes):
    return {**profile(), "schema": 4, "roles": [], "packages": [], **changes}


def expression(value):
    return "(builtins.fromJSON " + home.nix_value(json.dumps(value)) + ")"


def run_draft(operation, value, check=True):
    return evaluate(f'(import {ROOT}/lib/profile-drafts {{catalog = domain;}}).{operation} {expression(value)}', check=check)


class DraftContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.contract = evaluate(f'(import {ROOT}/lib/profile-drafts {{catalog = domain;}}).contract')

    def test_minimal_shape_and_custom_fields_survive_normalization(self):
        value = draft(roles=["support", "developer"], packages=["uv", "jj"],
                      capabilities=["recording", "office"], custom={"literal": "${untouched}"})
        value["identity"]["custom"] = "retain"
        actual = run_draft("normalize", value)
        self.assertEqual(actual, {**value, "roles": ["developer", "support"],
                                 "packages": ["jj", "uv"], "capabilities": ["office", "recording"],
                                 "host": evaluate(f'(import {ROOT}/lib/hosts.nix).normalize {{}}')})
        self.assertEqual(run_draft("normalize", actual), actual)
        self.assertNotIn("classifications", actual)
        self.assertNotIn("effectiveCapabilities", actual)
        self.assertNotIn("profiles", actual)

    def test_roles_are_independent_without_classifications(self):
        for role, metadata in self.contract["roles"].items():
            with self.subTest(role=role):
                actual = run_draft("resolve", draft(roles=[role]))
                self.assertEqual(actual["profile"]["roles"], [role])
                self.assertNotIn("classifications", actual)
                self.assertTrue(set(metadata["capabilities"]).issubset(actual["effectiveCapabilities"]))
        actual = run_draft("resolve", draft(roles=["support"], capabilities=["playback"]))
        self.assertNotIn("classifications", actual)
        self.assertNotIn("rustup", actual["applicationIds"])
        self.assertNotIn("libreoffice", actual["applicationIds"])

    def test_no_roles_means_shared_defaults_not_every_role(self):
        actual = run_draft("resolve", draft())
        self.assertNotIn("classifications", actual)
        self.assertEqual(actual["effectiveCapabilities"], self.contract["commonCapabilities"])
        for application in ("libreoffice", "vlc", "pinta", "devenv", "steam", "gnome-chess"):
            self.assertNotIn(application, actual["applicationIds"])

    def test_software_center_is_included_once_on_every_preset(self):
        center = "xinux-software-center"
        for foundation in evaluate("domain.foundationNames"):
            with self.subTest(foundation=foundation):
                base = run_draft("resolve", draft(foundation=foundation))
                self.assertEqual(base["wrappedApplicationIds"].count(center), 1)
                self.assertEqual(base["applications"][center]["recipe"], "foundation-xinux-software-center")
                self.assertEqual(base["applications"][center]["declaration"], "nix:nixpkgs-unstable:xinux-software-center")
                previous = draft(foundation=foundation, packages=["uv", center], roles=["developer"])
                self.assertEqual(run_draft("resolve", previous), run_draft("resolve", {**previous, "packages": ["uv"]}))
        self.assertNotEqual(run_draft("normalize", draft(packages=[center, center]), check=False).returncode, 0)

    def test_terminal_tools_follow_roles_and_explicit_choices_do_not_duplicate_them(self):
        both = ["lazygit", "lazyssh"]
        for roles, packages, expected in [
            ([], [], []),
            (["productivity"], [], []),
            (["support"], [], ["lazyssh"]),
            (["developer"], [], both),
            (["developer", "support"], both, both),
            ([], both, both),
        ]:
            with self.subTest(roles=roles, packages=packages):
                plan = run_draft("resolve", draft(roles=roles, packages=packages))
                self.assertEqual([name for name in plan["applicationIds"] if name in both], expected)

    def test_developer_role_uses_shared_unstable_devenv(self):
        actual = run_draft("resolve", draft(roles=["developer"]))
        self.assertEqual(actual["applications"]["devenv"], {
            "attribute": "devenv", "declaration": "nix:nixpkgs-unstable:devenv",
            "graphical": False, "input": "nixpkgs-unstable", "provider": "nix",
        })

    def test_gnomeos_developer_defers_host_tools_without_writing_implicit_choices(self):
        defaults = ["container-development", "project-tools"]
        tools = {"devcontainer", "podman-compose", "just", "uv"}
        developer = run_draft("resolve", draft(foundation="bluefin-gnomeos", roles=["developer"]))
        self.assertEqual(developer["profile"]["capabilities"], [])
        self.assertTrue(set(defaults).issubset(developer["effectiveCapabilities"]))
        self.assertTrue(tools.issubset(developer["applicationIds"]))
        self.assertNotIn("podman", developer["applicationIds"])
        for tool in ("devcontainer", "just"):
            self.assertEqual(developer["applications"][tool]["declaration"], f"host:{tool}")
        for tool in ("podman-compose", "uv"):
            self.assertEqual(developer["applications"][tool]["declaration"], f"nix:nixpkgs:{tool}")

        explicit = run_draft("resolve", draft(foundation="bluefin-gnomeos", roles=["developer"],
                                              capabilities=defaults, packages=["uv"]))
        self.assertEqual(explicit["effectiveCapabilities"], developer["effectiveCapabilities"])
        self.assertEqual(explicit["declarations"], developer["declarations"])

        for foundation, provider in (("bluefin-gnomeos", "host"), ("bluefin-dx", "nix")):
            selected = run_draft("resolve", draft(foundation=foundation, capabilities=defaults))
            for tool in ("devcontainer", "just"):
                self.assertEqual(selected["applications"][tool]["provider"], provider)

        for value in (draft(foundation="bluefin-gnomeos"),
                      draft(foundation="bluefin-gnomeos", roles=["support"]),
                      draft(foundation="bluefin-dx", roles=["developer"])):
            result = run_draft("resolve", value)
            self.assertTrue(set(defaults).isdisjoint(result["effectiveCapabilities"]))
            self.assertTrue(tools.isdisjoint(result["applicationIds"]))

    def test_dakota_owns_its_preinstalled_desktop_apps(self):
        stock_apps = {
            "audio-player", "distroshelf", "extension-manager", "firefox",
            "ghostty", "gradia", "ignition", "mission-center", "pinta",
        }
        for foundation, provider in (("bluefin-gnomeos", "host"), ("silverblue", "nix")):
            result = run_draft("resolve", draft(foundation=foundation, roles=["developer"],
                                                capabilities=["audio-player", "image-editing"], packages=["firefox"]))
            for app in stock_apps:
                self.assertEqual(result["applications"][app]["provider"], provider, app)
            self.assertEqual(result["applications"]["flatseal"]["provider"], "flatpak")

    def test_shared_capabilities_and_applications_are_deduplicated(self):
        actual = run_draft("resolve", draft(roles=["productivity", "support"], capabilities=["office", "image-editing"]))
        self.assertEqual(actual["applicationIds"].count("libreoffice"), 1)
        self.assertEqual(actual["applicationIds"].count("pinta"), 1)
        self.assertEqual(actual["declarations"].count("nix:nixpkgs:gradia"), 1)
        self.assertEqual(actual["effectiveCapabilities"].count("image-editing"), 1)

    def test_camera_controls_follow_declared_hardware_and_chrome_is_optional(self):
        generic = run_draft("resolve", draft())
        dell = run_draft("resolve", draft(hardware="dell-xps-9350-intel"))
        explicit = run_draft("resolve", draft(capabilities=["camera-controls", "chromium"]))
        self.assertNotIn("camera-controls", generic["applicationIds"])
        self.assertNotIn("google-chrome", dell["applicationIds"])
        self.assertIn("camera-controls", dell["applicationIds"])
        self.assertIn("camera-controls", explicit["applicationIds"])
        self.assertNotIn("chromium", explicit["applicationIds"])
        self.assertEqual(explicit["applications"]["google-chrome"]["declaration"], "nix:nixpkgs:google-chrome")
        for names in (["google-chrome"], ["chromium", "google-chrome"]):
            self.assertEqual(run_draft("resolve", draft(capabilities=["camera-controls", *names])), explicit)

    def test_large_applications_and_launchers_are_optional(self):
        large = {"krita", "kdenlive", "blender", "obs", "steam", "heroic", "lutris", "jellyfin"}
        actual = run_draft("resolve", draft(roles=["productivity"], capabilities=["playback", "image-editing", "casual-games"]))
        self.assertTrue(large.isdisjoint(actual["applicationIds"]))
        self.assertIn("gnome-chess", actual["applicationIds"])
        self.assertIn("gnuchess", actual["applicationIds"])
        explicit = run_draft("resolve", draft(capabilities=["casual-games", "steam"]))
        self.assertIn("steam", explicit["applicationIds"])
        self.assertNotIn("heroic", explicit["applicationIds"])

    def test_bazzite_delegates_bundled_launchers_to_the_host(self):
        selection = ["steam", "lutris"]
        bazzite = run_draft("resolve", draft(foundation="bazzite", capabilities=selection))
        bluefin = run_draft("resolve", draft(foundation="bluefin", capabilities=selection))
        for name in selection:
            with self.subTest(application=name):
                self.assertEqual(bazzite["applications"][name]["provider"], "host")
                self.assertIn(f"host:{name}", bazzite["declarations"])
                self.assertNotIn(name, bazzite["wrappedApplicationIds"])
                self.assertEqual(bluefin["applications"][name]["provider"], "nix")
                self.assertIn(name, bluefin["wrappedApplicationIds"])

    def test_graphical_nix_apps_are_wrapped_and_flatpak_exceptions_are_verified(self):
        actual = run_draft("resolve", draft(roles=list(self.contract["roles"]), capabilities=list(self.contract["capabilities"])))
        self.assertEqual(set(actual["wrappedApplicationIds"]),
                         {name for name, app in actual["applications"].items() if app["provider"] == "nix" and app["graphical"]})
        self.assertNotIn("gnuchess", actual["wrappedApplicationIds"])
        self.assertEqual(actual["graphics"]["preferredBackend"], "nixgl-mesa")
        self.assertFalse(actual["graphics"]["globalLibraryExports"])
        verification = evaluate(f'(import {ROOT}/lib/profile-drafts {{catalog = domain;}}).verification')
        for app in actual["applications"].values():
            if app["provider"] == "flatpak":
                evidence = verification["applications"][app["id"]]
                self.assertIs(evidence["verified"], True)
                self.assertTrue(evidence["evidence"].startswith("https://flathub.org/api/v2/appstream/"))
        self.assertEqual(actual["applications"]["spider"]["provider"], "flatpak")

    def test_unknown_or_duplicate_selections_are_rejected(self):
        for change in ({"schema": 2}, {"schema": True}, {"roles": ["unknown"]}, {"roles": ["productivity", "productivity"]},
                       {"packages": ["unknown"]}, {"capabilities": ["unknown"]}, {"capabilities": ["office", "office"]},
                       {"capabilities": [["office"]]}, {"capabilities": None}, {"identity": None}, {"hardware": "unknown"}):
            with self.subTest(change=change):
                self.assertNotEqual(run_draft("normalize", draft(**change), check=False).returncode, 0)

    def test_unverified_flatpak_cannot_enter_the_draft_resolution(self):
        result = evaluate(f'''let
          contract = import {ROOT}/lib/profile-drafts/contract.nix {{catalog = domain;}};
          altered = contract // {{applications = contract.applications // {{
            flatseal = contract.applications.flatseal // {{id = "unknown.Unverified";}};
          }};}};
        in (import {ROOT}/lib/profile-drafts {{catalog = domain; applicationContract = altered;}}).resolve {expression(draft())}''', check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("verification", result.stderr)

    def test_production_reader_catalog_and_default_writer_use_four(self):
        actual = evaluate(f'''{{
          catalog = import {ROOT}/lib/profile-catalog.nix {{ domainCatalog = domain; inherit lib; version = "fixture"; }};
          canRead = builtins.tryEval ((import {ROOT}/lib/normalize-profile.nix {{catalog = domain;}}) {expression(draft())});
        }}''')
        self.assertTrue(actual["canRead"]["success"])
        self.assertEqual(len(actual["catalog"]["roles"]), 3)
        self.assertIn("productivity", actual["catalog"]["roles"])
        self.assertEqual(actual["catalog"]["profileCapabilities"]["normalizeSchemas"], [4])
        self.assertEqual(actual["catalog"]["profileCapabilities"]["writeSchema"], 4)

    def test_production_four_normalizer_preserves_capabilities_and_extensions(self):
        value = draft(roles=["productivity", "developer"], capabilities=["recording", "office"], custom={"keep": True})
        actual = evaluate(f'(import {ROOT}/lib/normalize-profile.nix {{catalog = domain;}}) {expression(value)}')
        self.assertEqual(actual, run_draft("normalize", value))


if __name__ == "__main__":
    unittest.main()
