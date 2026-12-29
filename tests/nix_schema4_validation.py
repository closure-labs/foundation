"""Evaluate actual schema-4 composition in bounded batches; never activate."""

from nix_matrix import arguments, evaluate
from test_profile_validation import profile


def cases():
    import json
    from test_home import ROOT
    return json.loads((ROOT / "modules/ci/profiles/_cases.json").read_text())["schema4"]


def main():
    profiles = cases()
    args = arguments(profiles)
    for name, value, actual in evaluate("schema4-composition.nix", profiles, args.selected, args.batch_size):
        assert actual["homeManagerCliInstalled"] is True, (name, "Home Manager CLI missing from installed packages")
        assert actual["bootstrap"] and actual["applicationPlan"] and actual["native"], name
        assert actual["duplicateApps"] == [], (name, actual["duplicateApps"])
        assert actual["gpu"] is False and actual["graphics"] == "nix-system-graphics"
        assert "writeBoundary" in actual["daemonCheck"]["before"]
        assert "writeBoundary" in actual["activation"]["after"]
        assert "installPackages" in actual["activation"]["before"]
        assert "flatpak-managed-install" not in actual["services"]
        for packages in actual["sources"].values():
            assert packages == sorted(set(packages)), (name, packages)
        assert "LD_LIBRARY_PATH" not in actual["environment"]
        assert ("espanso" in actual["services"]) == (name in ("capabilities", "all"))
        assert actual["ghosttyConfigured"] == (name in ("capabilities", "dell-mixed", "all"))
        assert "finite-grist" not in actual["desktopEntries"]
        assert "finite-vates-notes" not in actual["desktopEntries"]
        assert ("camera-controls" in actual["packages"]) == (name in ("dell-mixed", "all"))
        assert ("google-chrome" in actual["packages"]) == (name in ("capabilities", "all"))
        for role in value["roles"]:
            assert actual["environment"]["FINITE_ROLE_" + role.upper()] == "1"
        if name == "capabilities":
            assert not any(key.startswith("FINITE_ROLE_") for key in actual["environment"])
        print(f"Schema-4 {name}: actual membership, Nami declarations, services and backend passed", flush=True)


if __name__ == "__main__":
    main()
