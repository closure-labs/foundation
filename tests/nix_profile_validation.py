"""Exercise real locked target resolution without downloads or activation.

Run from tests/nix-check.sh; unlike the offline fixtures this needs a Nix daemon.
"""
import copy
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

from test_home import ROOT, home
from test_profile_validation import profile


def target(directory, *, normalizer, candidate=False, descriptor=True):
    directory.mkdir()
    shutil.copytree(ROOT / "lib", directory / "lib")
    shutil.copytree(ROOT / "modules", directory / "modules")
    shutil.copyfile(ROOT / "VERSION", directory / "VERSION")
    for name in ("catalog.nix", "home-catalog.nix", "normalize-profile.nix", "hosts.nix"):
        (directory / name).write_text("import ./lib/" + name + "\n")
    shutil.copyfile(ROOT / "lib/profile-capabilities.json", directory / "profile-capabilities.json")
    if candidate:
        role = directory / "modules/roles/future"
        role.mkdir()
        (role / "_feature.nix").write_text('''{ id="roles/future"; metadata.role = {
          name="future"; label="Future"; order=5;
        }; dependencies=[]; }''')
    directory.joinpath("flake.nix").write_text('''{
      outputs = _: let
        lib = {
          inherit (builtins) mapAttrs;
          genAttrs = names: f: builtins.listToAttrs (map (name: { inherit name; value = f name; }) names);
        };
        base = import ./catalog.nix;
        catalog = base;
      in { lib = {
        homeCatalog = import ./home-catalog.nix { domainCatalog = catalog; inherit lib; version = "fixture"; };
        CAPABILITIES
        NORMALIZER
      }; };
    }'''.replace("CAPABILITIES", "profileCapabilities = builtins.fromJSON (builtins.readFile ./profile-capabilities.json);" if normalizer and descriptor else "").replace("NORMALIZER", "normalizeProfile = import ./normalize-profile.nix { inherit catalog; };" if normalizer else ""))


def main():
    with tempfile.TemporaryDirectory(prefix="foundation-nix-validation-") as temporary:
        base = Path(temporary)
        # Deliberately stale and unusable: staged validation must never read it.
        def quiet_run(command, **kwargs):
            return subprocess.run(command, check=True, text=True, stderr=subprocess.PIPE, **kwargs)
        with patch.object(home, "run", side_effect=quiet_run), patch.dict(os.environ, FINITE_FOUNDATION_CATALOG=str(base / "missing-caller-catalog"),
                                                                        FINITE_RUNNING_PROFILE_PATH=str(base / "no-running-image")):
            for name, normalizer, candidate in (("current", True, False), ("candidate", True, True)):
                selected = base / name
                target(selected, normalizer=normalizer, candidate=candidate)
                stage = base / (name + "-consumer")
                stage.mkdir()
                stage.joinpath("flake.nix").write_text('''{
                  inputs.foundation.url = URL;
                  # A misleading caller catalog must not override the input's API.
                  outputs = _: { lib.homeCatalog = throw "used consumer catalog"; };
                }'''.replace("URL", home.nix_value("path:" + str(selected))))
                value = profile()
                if candidate:
                    value["roles"].append("future")
                home.write_json(stage / "profile.json", value)
                home.run(["nix", "flake", "lock", "path:" + str(stage)])
                lock_bytes = stage.joinpath("flake.lock").read_bytes()
                selected_bytes = selected.joinpath("flake.nix").read_bytes()
                expected = copy.deepcopy(value)
                expected.update(roles=(["future"] if candidate else []) + ["developer", "support"], packages=["jj", "uv"], capabilities=value.get("capabilities", []),
                                host={"system": "x86_64-linux", "desktop": "gnome", "formFactor": "generic", "cpu": "generic", "gpus": [],
                                      "model": "generic", "camera": False, "fingerprint": False})
                # Mutable local inputs must never supply unlocked content. Nix may
                # reject the changed path or reuse its already cached locked source.
                selected.joinpath("flake.nix").write_text('{ outputs = _: throw "used unlocked input"; }')
                try:
                    locked = home.validate_staged_profile(stage)
                except subprocess.CalledProcessError:
                    pass
                else:
                    assert locked == expected, (name, "did not use locked source", locked)
                finally:
                    selected.joinpath("flake.nix").write_bytes(selected_bytes)
                assert stage.joinpath("flake.lock").read_bytes() == lock_bytes
                assert home.read_json(stage / "profile.json") == value
                actual = home.validate_staged_profile(stage)
                assert actual == expected, (name, actual)
                assert stage.joinpath("flake.lock").read_bytes() == lock_bytes
                assert home.read_json(stage / "profile.json") == value
                value["roles"] = ["missing"]
                home.write_json(stage / "profile.json", value)
                try:
                    home.validate_staged_profile(stage)
                except (ValueError, subprocess.CalledProcessError):
                    pass
                else:
                    raise AssertionError(f"{name} accepted an unknown role")
                print(f"Locked {name} target normalization and rejection passed", flush=True)

                if normalizer and not candidate:
                    value = {**profile(), "schema": 4, "roles": ["support", "productivity"],
                             "capabilities": ["recording"], "custom": {"preserve": True}}
                    home.write_json(stage / "profile.json", value)
                    actual = home.validate_staged_profile(stage)
                    assert actual == {**value, "roles": ["productivity", "support"], "packages": ["jj", "uv"],
                        "host": {"system": "x86_64-linux", "desktop": "gnome", "formFactor": "generic", "cpu": "generic", "gpus": [],
                                 "model": "generic", "camera": False, "fingerprint": False}}
                    assert home.read_json(stage / "profile.json") == value
                    assert stage.joinpath("flake.lock").read_bytes() == lock_bytes
                    print("Locked schema-4 reader preserves capabilities/extensions without writing", flush=True)

            # Legacy generated standalone flakes use their own lib API.
            standalone = base / "standalone"
            target(standalone, normalizer=True)
            home.write_json(standalone / "profile.json", profile())
            home.run(["nix", "flake", "lock", "path:" + str(standalone)])
            assert home.validate_staged_profile(standalone)["roles"] == ["developer", "support"]
            print("Standalone target normalization passed", flush=True)

            for name, capabilities in (("unsupported", {"schema": 1, "initializeSchemas": [1, 2], "normalizeSchemas": [2], "writeSchema": 2, "catalogSchemas": [2]}),
                                       ("malformed", None)):
                selected = base / (name + "-capabilities")
                target(selected, normalizer=True)
                home.write_json(selected / "profile-capabilities.json", capabilities)
                home.write_json(selected / "profile.json", profile())
                home.run(["nix", "flake", "lock", "path:" + str(selected)])
                try:
                    home.validate_staged_profile(selected)
                except (ValueError, subprocess.CalledProcessError):
                    pass
                else:
                    raise AssertionError(f"Accepted {name} target capabilities")
                print(f"Explicit {name} target capabilities rejected without fallback", flush=True)

            # Check the actual public export, rather than only the fixture API.
            expression = 'let f = builtins.getFlake ' + home.nix_value("path:" + ROOT.as_uri().removeprefix("file:")) + '; in f.lib.normalizeProfile '
            expression += '(builtins.fromJSON ' + home.nix_value(json.dumps(profile())) + ')'
            actual = json.loads(home.capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
            assert actual["roles"] == ["developer", "support"]
            print("Foundation public normalization export passed", flush=True)

            expression = '''let f = builtins.getFlake ''' + home.nix_value("path:" + ROOT.as_uri().removeprefix("file:")) + ''';
              pkgs = f.lib.inputs.nixpkgs.legacyPackages.x86_64-linux;
              packages = f.packages.x86_64-linux;
              apps = f.apps.x86_64-linux;
              domain = f.lib.catalog;
              withImages = domain // {
                foundationsByName = builtins.mapAttrs (name: value: value // {
                  profiles.generic-x86_64.name = if name == "bluefin" then "finite" else "finite-dev";
                }) domain.foundationsByName;
              };
            in {
              default = f.lib.homeCatalog;
              current = f.lib.homeCatalogForSchema 4;
              custom = f.lib.mkHomeCatalog { domainCatalog = withImages; };
              # Compare the exact catalog derivations without building during evaluation.
              expected = (pkgs.writeText "home-profile-catalog.json" (builtins.toJSON f.lib.homeCatalog)).drvPath;
              applications = (f.lib.mkApplications { inherit pkgs; }).profileCatalog.drvPath;
              packaged = packages.home-profile-catalog.drvPath;
              commands = builtins.mapAttrs (name: package:
                apps.${name}.program == pkgs.lib.getExe package
              ) (builtins.intersectAttrs apps packages);
            }'''
            catalogs = json.loads(home.capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
            assert catalogs["default"] == catalogs["current"]
            assert len(catalogs["current"]["roles"]) == 3
            for capability in ("container-development", "project-tools"):
                assert catalogs["current"]["capabilities"][capability]["group"] == "development"
            assert catalogs["current"]["capabilities"]["storage-diagnostics"]["group"] == "support"
            assert catalogs["current"]["profileCapabilities"]["writeSchema"] == 4
            assert catalogs["expected"] == catalogs["applications"] == catalogs["packaged"]
            commands = catalogs["commands"]
            assert {"default", "foundation", "home-init", "home-profile", "tack"} <= commands.keys()
            assert all(commands.values()), commands
            assert catalogs["custom"]["foundations"]["bluefin"]["profiles"] == {"generic-x86_64": "finite"}
            assert "classifications" not in catalogs["custom"]
            print("API/application/package catalogs agree; schema-4 image mappings pass", flush=True)

            selected = base / "unsupported-profile"
            target(selected, normalizer=True)
            home.write_json(selected / "profile.json", {**profile(), "schema": 2})
            home.run(["nix", "flake", "lock", "path:" + str(selected)])
            before = home.tree_digest(selected)
            try:
                home.validate_staged_profile(selected)
            except (ValueError, subprocess.CalledProcessError):
                pass
            else:
                raise AssertionError("Accepted unsupported persisted profile")
            assert home.tree_digest(selected) == before
            print("Unsupported persisted profile rejected without writes", flush=True)

            selected = base / "descriptor-absent-source"
            target(selected, normalizer=True, descriptor=False)
            home.write_json(selected / "profile.json", {**profile(), "schema": 4, "capabilities": []})
            home.run(["nix", "flake", "lock", "path:" + str(selected)])
            before = home.tree_digest(selected)
            try:
                home.validate_staged_profile(selected)
            except subprocess.CalledProcessError:
                pass
            else:
                raise AssertionError("Descriptor-absent target implied schema-4 support")
            assert home.tree_digest(selected) == before
            print("Schema-4 normalizer without explicit capabilities rejected without writes", flush=True)

            expression = 'import ' + home.nix_value(str(ROOT / "tests/draft-providers.nix")) + ' { foundation = builtins.getFlake '
            expression += home.nix_value("path:" + ROOT.as_uri().removeprefix("file:")) + '; }'
            providers = json.loads(home.capture(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression]))
            assert providers and all(app["available"] for app in providers.values()), providers
            print(f"All {len(providers)} application declarations match the Den Nami profile (no builds)", flush=True)


if __name__ == "__main__":
    main()
