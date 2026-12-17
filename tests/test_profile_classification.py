"""Offline catalog contracts and selector round trips with a fake desktop."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
ROLE_NAMES = ["developer", "productivity", "support"]
# The projection only needs these two standard library operations. Keeping
# them local makes the fixture independent of a Nix daemon or fetched inputs;
# the full Home Manager evaluations also exercise the real nixpkgs library.
NIX_SETUP = f'''
let
  lib = {{
    inherit (builtins) mapAttrs;
    genAttrs = names: f: builtins.listToAttrs (map (name: {{ inherit name; value = f name; }}) names);
  }};
  domain = import {ROOT}/lib/catalog.nix;
  project = domainCatalog: import {ROOT}/lib/home-catalog.nix {{
    inherit domainCatalog lib;
    version = "fixture";
  }};
in
'''


def evaluate(expression, check=True):
    result = subprocess.run(
        ["nix-instantiate", "--eval", "--strict", "--json", "--expr", NIX_SETUP + expression],
        text=True, capture_output=True, check=check,
    )
    return json.loads(result.stdout) if check else result


class CatalogTests(unittest.TestCase):
    def test_groups_cover_catalog_and_report_existing_base(self):
        data = evaluate(f'''let
          catalog = import {ROOT}/lib/profile-catalog.nix {{ domainCatalog = domain; inherit lib; version = "fixture"; }};
          composition = import {ROOT}/lib/profile-drafts {{ catalog = domain; }};
          default = builtins.fromJSON (builtins.readFile {ROOT}/profile.json);
        in {{
          inherit (catalog) packageGroups capabilities packages;
          base = (composition.resolve default).applicationIds;
          kdeBase = (composition.resolve (default // {{
            foundation = "bazzite";
            host = (default.host or {{}}) // {{ desktop = "kde"; }};
          }})).applicationIds;
          applications = builtins.attrNames composition.contract.applications;
        }}''')
        groups = data["packageGroups"]
        self.assertEqual(groups["base"]["applications"], data["base"])
        gnome_apps = groups["base"]["desktopApplications"]["gnome"]
        self.assertEqual(sorted(gnome_apps), ["extension-manager", "refine"])
        self.assertEqual(sorted(data["kdeBase"] + gnome_apps), data["base"])
        self.assertEqual([name for name, group in groups.items() if group["common"]], ["base"])
        self.assertEqual(sorted(app for group in groups.values() for app in group["applications"]),
                         data["applications"])
        self.assertEqual(sorted(pkg for group in groups.values() for pkg in group["optionalPackages"]),
                         sorted(data["packages"]))
        for group in groups.values():
            self.assertEqual(sorted(sum([group[k] for k in ("graphical", "binaries", "services", "fonts")], [])),
                             group["applications"])
        self.assertIn("thunderbird", groups["office"]["graphical"])
        self.assertIn("obs", groups["media"]["graphical"])
        self.assertIn("jj", groups["development"]["binaries"])
        self.assertIn("bitwarden-cli", groups["base"]["binaries"])
        self.assertIn("xinux-software-center", groups["base"]["graphical"])
        self.assertNotIn("xinux-software-center", data["packages"])
        self.assertIn("hack-font", groups["desktop"]["fonts"])
        self.assertIn("espanso", groups["support"]["services"])
        self.assertEqual(data["capabilities"]["mail"]["group"], "office")
        self.assertEqual(data["capabilities"]["storage-diagnostics"]["group"], "support")
        self.assertEqual(data["packages"]["uv"]["group"], "development")

    def test_storage_diagnostics_is_optional_on_every_preset(self):
        cases = evaluate(f'''let
          loader = import {ROOT}/modules/flake/features/_loader.nix {{}};
          selection = import {ROOT}/modules/profiles/composition/_selection.nix;
          default = builtins.fromJSON (builtins.readFile {ROOT}/profile.json);
          check = foundation: let
            profile = default // {{
              inherit foundation;
              roles = [];
              packages = [];
              host = default.host // {{ desktop = domain.foundationsByName.${{foundation}}.desktop; }};
            }};
            resolve = capabilities: let
              selected = selection (profile // {{ inherit capabilities; }});
            in loader.closure selected.schema selected.roots;
            base = resolve [];
            withStorage = resolve [ "storage-diagnostics" ];
          in {{
            enabledByDefault = builtins.any (id: builtins.elem id base)
              [ "capabilities/storage-diagnostics" "home/storage" ];
            additions = builtins.filter (id: !(builtins.elem id base)) withStorage;
          }};
        in lib.genAttrs domain.foundationNames check''')
        self.assertGreaterEqual(set(cases), {"finite", "bluefin", "bluefin-dx", "silverblue", "bazzite"})
        for preset, result in cases.items():
            with self.subTest(preset=preset):
                self.assertFalse(result["enabledByDefault"])
                self.assertEqual(result["additions"], ["capabilities/storage-diagnostics", "home/storage"])

    def test_roles_have_distinct_purposes_without_classifications(self):
        catalog = evaluate("project domain")
        self.assertNotIn("classifications", catalog)
        self.assertEqual(set(catalog["roles"]), set(ROLE_NAMES))
        for role in catalog["roles"].values():
            self.assertNotIn("classification", role)

    def test_finite_image_mapping_and_existing_flags_are_preserved(self):
        data = evaluate('''{
          catalog = project (domain // {
            foundationsByName = builtins.mapAttrs (name: foundation: foundation // {
              profiles.generic-x86_64.name = if name == "bluefin" then "finite" else "finite-dev";
            }) domain.foundationsByName;
          });
        }''')
        self.assertEqual(data["catalog"]["foundations"]["bluefin"]["profiles"],
                         {"generic-x86_64": "finite"})
        self.assertEqual(data["catalog"]["foundations"]["bluefin-dx"]["profiles"],
                         {"generic-x86_64": "finite-dev"})


class SelectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = evaluate(f'import {ROOT}/lib/profile-catalog.nix {{domainCatalog=domain; inherit lib; version="fixture";}}')

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.profile = self.root / "profile.json"
        self.profile.write_text(json.dumps({
            "schema": 4, "roles": ["developer", "productivity"], "packages": ["uv"], "capabilities": [],
        }))
        self.catalog_path = self.root / "catalog.json"
        self.catalog_path.write_text(json.dumps(self.catalog))
        self.log = self.root / "events.jsonl"
        for name in ("zenity", "foundation-home-apply"):
            mock = self.bin / name
            mock.write_text(f"#!{sys.executable}\n" + '''import json, os, sys
from pathlib import Path
name = Path(sys.argv[0]).name
if name == "foundation-home-apply" and os.environ.get("FOUNDATION_CONFIGURE_DIALOG") != "1":
    sys.exit(3)
if name == "foundation-home-apply" and "--editor-context" in sys.argv:
    if os.environ.get("SELECTOR_BUSY") == "context":
        sys.exit(75)
    value = json.loads(Path(os.environ["FINITE_HOME_PROFILE_PATH"]).read_text())
    catalog = json.loads(Path(os.environ["FINITE_FOUNDATION_CATALOG"]).read_text())
    print(json.dumps({"schema": 1, "profile": value, "catalog": catalog}))
    sys.exit(0)
with Path(os.environ["SELECTOR_LOG"]).open("a") as stream:
    stream.write(json.dumps([name, *sys.argv[1:]]) + "\\n")
retry = Path(os.environ["SELECTOR_LOG"]).with_suffix(".retried")
if name == "zenity" and "--question" in sys.argv:
    sys.exit(0 if os.environ.get("SELECTOR_RETRY") == "yes" else 1)
if name == "zenity":
    stage = ("packages" if "--title=Configure Foundation packages" in sys.argv else
             "capabilities" if "--title=Additional capabilities" in sys.argv else
             "review" if "--text-info" in sys.argv else "roles")
    if os.environ.get("SELECTOR_CANCEL") == stage or (
            stage == "review" and retry.exists() and os.environ.get("SELECTOR_CANCEL") == "second-review"):
        sys.exit(1)
    if stage != "review":
        print(os.environ.get("SELECTOR_PACKAGES", "jj,uv") if stage == "packages" else
              os.environ.get("SELECTOR_CAPABILITIES", "recording") if stage == "capabilities" else
              os.environ.get("SELECTOR_ROLES", "developer,support"))
elif not retry.exists() and os.environ.get("SELECTOR_BUSY") == ("preview" if "--preview" in sys.argv else "approve"):
    retry.touch()
    sys.exit(75)
elif "--preview" in sys.argv:
    print(json.dumps({"schema": 1, "preview": {"status": "preview", "activationAllowed": False},
                      "summary": "Review app and provider changes. Existing Flatpaks and data are kept.",
                      "approvalToken": ("b" if retry.exists() else "a") * 64}))
else:
    sys.exit(int(os.environ.get("SELECTOR_APPLY_STATUS", "0")))
''')
            mock.chmod(0o755)
        self.env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ["PATH"],
                        FINITE_HOME_PROFILE_PATH=str(self.profile),
                        FINITE_FOUNDATION_CATALOG=str(self.catalog_path), SELECTOR_LOG=str(self.log))

    def run_selector(self, *arguments, **overrides):
        before = self.profile.read_bytes()
        result = subprocess.run(["bash", str(ROOT / "modules/home/commands/_assets/foundation-configure"), *arguments],
                                env={**self.env, **overrides}, text=True, capture_output=True, timeout=20)
        self.assertEqual(self.profile.read_bytes(), before)
        events = [json.loads(x) for x in self.log.read_text().splitlines()] if self.log.exists() else []
        return result, events

    def test_accept_preserves_ids_checked_state_and_single_apply(self):
        result, events = self.run_selector(SELECTOR_PACKAGES="firefox,jj,uv")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([x[0] for x in events], ["zenity", "zenity", "zenity", "foundation-home-apply", "zenity", "foundation-home-apply", "zenity"])
        roles = events[0]
        self.assertIn("--hide-column=3", roles)
        self.assertIn("--print-column=3", roles)
        start = roles.index("TRUE")
        self.assertEqual(roles[start:], [
            "TRUE", "Developer", "developer",
            "TRUE", "Office and mail", "productivity",
            "FALSE", "Support", "support",
        ])
        packages = events[1]
        self.assertIn("--column=Category", packages)
        self.assertIn("--hide-column=5", packages)
        self.assertIn("--print-column=5", packages)
        rows = packages[packages.index("FALSE"):]
        ids = rows[4::5]
        self.assertEqual(ids, [
            "firefox", "lazygit", "herdr", "jj", "uv", "lazyssh", "ungoogled-chromium",
            "hack-font", "element", "zoom", "1password", "1password-cli", "opencode",
            "chatgpt-desktop", "claude-desktop", "codex-cli", "claude-code",
        ])
        self.assertEqual(rows[1::5], ["Base"] + ["Development"] * 4 + ["IT and support"]
                         + ["Desktop and browsers"] * 2 + ["Communication"] * 2
                         + ["Security"] * 2 + ["AI"] * 5)
        self.assertEqual(rows[0::5], ["TRUE" if package == "uv" else "FALSE" for package in ids])
        self.assertIn("--info", events[-1])
        self.assertEqual(events[-2], ["foundation-home-apply", "--roles", "developer,support", "--packages", "firefox,jj,uv", "--capabilities", "recording", "--approve-preview", "a" * 64])

    def test_cancel_either_dialog_never_applies(self):
        for stage, count in (("roles", 1), ("packages", 2)):
            with self.subTest(stage=stage):
                self.log.unlink(missing_ok=True)
                result, events = self.run_selector(SELECTOR_CANCEL=stage)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([x[0] for x in events], ["zenity"] * count)

    def test_empty_selections_are_passed_as_empty_arguments(self):
        result, events = self.run_selector(SELECTOR_ROLES="", SELECTOR_PACKAGES="")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--info", events[-1])
        self.assertEqual(events[-2], ["foundation-home-apply", "--roles", "", "--packages", "", "--capabilities", "recording", "--approve-preview", "a" * 64])

    def test_apply_failure_propagates(self):
        result, events = self.run_selector(SELECTOR_APPLY_STATUS="7")
        self.assertEqual(result.returncode, 7)
        self.assertIn("--error", events[-1])
        self.assertEqual(sum(x[0] == "foundation-home-apply" for x in events), 2)

    def test_busy_at_start_explains_first_login_before_any_picker(self):
        result, events = self.run_selector(SELECTOR_BUSY="context")
        self.assertEqual(result.returncode, 75)
        self.assertEqual(len(events), 1)
        self.assertIn("--info", events[0])
        self.assertIn("first sign-in", " ".join(events[0]))

    def test_busy_at_apply_keeps_choices_but_demands_new_review(self):
        result, events = self.run_selector(SELECTOR_BUSY="approve", SELECTOR_RETRY="yes")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(sum("--list" in x for x in events), 3)
        self.assertIn("--question", events[6])
        self.assertEqual(events[3], events[7])
        self.assertIn("--text-info", events[8])
        self.assertEqual(events[5][-1], "a" * 64)
        self.assertEqual(events[9], events[5][:-1] + ["b" * 64])

    def test_discard_after_busy_preview_never_applies(self):
        result, events = self.run_selector(SELECTOR_BUSY="preview")
        self.assertEqual(result.returncode, 75, result.stderr)
        self.assertIn("--question", events[-1])
        self.assertFalse(any("--approve-preview" in event for event in events))

    def test_download_failure_offers_review_without_retrying(self):
        result, events = self.run_selector(SELECTOR_APPLY_STATUS="69")
        self.assertEqual(result.returncode, 69)
        self.assertIn("--question", events[-1])
        self.assertIn("download failed", " ".join(events[-1]))
        self.assertEqual(sum("--approve-preview" in event for event in events), 1)

    def test_cancel_new_review_never_retries_apply(self):
        result, events = self.run_selector(SELECTOR_BUSY="approve", SELECTOR_RETRY="yes", SELECTOR_CANCEL="second-review")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--text-info", events[-1])
        self.assertEqual(sum("--approve-preview" in event for event in events), 1)

    def test_rows_come_from_catalog_including_unclassified_custom_roles(self):
        catalog = copy.deepcopy(self.catalog)
        catalog["roles"] = {"support": {**catalog["roles"]["support"], "label": "Custom Support"}}
        catalog["packages"] = {"uv": catalog["packages"]["uv"]}
        # A new editor can still use a previously published catalog.
        catalog.pop("packageGroups")
        catalog["packages"]["uv"].pop("group")
        catalog["packages"]["uv"].pop("category")
        self.catalog_path.write_text(json.dumps(catalog))
        result, events = self.run_selector()
        self.assertEqual(result.returncode, 0, result.stderr)
        start = events[0].index("FALSE")
        self.assertEqual(events[0][start:], ["FALSE", "Custom Support", "support"])
        start = events[1].index("TRUE")
        self.assertEqual(events[1][start:], ["TRUE", "", "uv", "Python package and project manager", "uv"])

    def test_missing_or_invalid_catalog_fails_before_dialogs(self):
        malformed_role = copy.deepcopy(self.catalog)
        malformed_role["roles"]["developer"]["label"] = []
        malformed_package = copy.deepcopy(self.catalog)
        malformed_package["packages"]["uv"]["description"] = 42
        malformed_package_category = copy.deepcopy(self.catalog)
        malformed_package_category["packages"]["firefox"]["category"] = []
        malformed_category = copy.deepcopy(self.catalog)
        malformed_category["packageGroups"]["office"]["label"] = []
        for contents in (None, "not JSON", "{}", json.dumps(malformed_role),
                         json.dumps(malformed_package), json.dumps(malformed_package_category),
                         json.dumps(malformed_category)):
            with self.subTest(contents=contents):
                if contents is None:
                    self.catalog_path.unlink(missing_ok=True)
                else:
                    self.catalog_path.write_text(contents)
                result, events = self.run_selector()
                self.assertNotEqual(result.returncode, 0)
                self.assertEqual(events, [])
                self.assertIn("catalog", result.stderr.lower())

    def test_schema_four_requires_a_capability_catalog_before_any_dialog(self):
        catalog = copy.deepcopy(self.catalog)
        catalog.pop("capabilities")
        self.catalog_path.write_text(json.dumps(catalog))
        value = {"schema": 4, "roles": ["productivity", "developer"], "packages": ["jj"],
                 "capabilities": ["recording"], "custom": {"retain": True}}
        self.profile.write_text(json.dumps(value))
        result, events = self.run_selector()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(events, [])
        self.assertIn("capability catalog", result.stderr)

    def schema_four(self):
        self.profile.write_text(json.dumps({"schema": 4, "roles": ["productivity"], "packages": ["uv"],
                                           "capabilities": ["recording"]}))

    def test_schema_four_checks_only_explicit_capabilities_and_reviews_exact_selections(self):
        self.schema_four()
        result, events = self.run_selector(SELECTOR_ROLES="productivity,support", SELECTOR_CAPABILITIES="recording,notes")
        self.assertEqual(result.returncode, 0, result.stderr)
        dialog = events[2]
        rows = dialog[dialog.index("FALSE"):]
        self.assertIn("--column=Category", dialog)
        checked = dict(zip(rows[4::5], rows[0::5]))
        groups = dict(zip(rows[4::5], rows[1::5]))
        self.assertEqual(groups["mail"], "Office")
        self.assertEqual(groups["recording"], "Media")
        self.assertNotIn("essentials", groups)
        self.assertEqual(checked["office"], "FALSE")
        self.assertNotIn("desktop-tools", checked)
        self.assertEqual(checked["recording"], "TRUE")
        preview, review, applied = events[3:-1]
        expected = ["foundation-home-apply", "--roles", "productivity,support", "--packages", "jj,uv", "--capabilities", "recording,notes"]
        self.assertEqual(preview, expected + ["--preview"])
        self.assertIn("--text-info", review)
        self.assertEqual(applied, expected + ["--approve-preview", "a" * 64])
        self.assertIn("Office and mail", events[0])

    def test_cancellation_at_every_schema_four_dialog_never_applies(self):
        self.schema_four()
        for stage in ("roles", "packages", "capabilities", "review"):
            self.log.unlink(missing_ok=True)
            result, events = self.run_selector(SELECTOR_CANCEL=stage)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertFalse(any(event[0] == "foundation-home-apply" and "--preview" not in event for event in events))

    def test_unsupported_profile_is_rejected_before_dialogs(self):
        self.profile.write_text(json.dumps({"schema": 2, "roles": ["developer"], "packages": []}))
        result, events = self.run_selector()
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(events, [])

    def test_removed_conversion_flag_is_rejected_before_dialogs(self):
        result, events = self.run_selector("--migrate-profile")
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(events, [])


if __name__ == "__main__":
    unittest.main()
