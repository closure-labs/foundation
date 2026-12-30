"""Evaluate current host compositions in bounded batches; never activate."""
import configparser
import json

from test_home import ROOT
from test_profile_validation import profile
from nix_matrix import arguments, evaluate

GNOME_PORTAL = "systemd/user/xdg-desktop-portal-gnome.service.d/20-display-backend.conf"


def cases():
    import json
    from test_home import ROOT
    return json.loads((ROOT / "modules/ci/profiles/_cases.json").read_text())["hosts"]


def main():
    profiles = cases()
    args = arguments(profiles)
    for name, value, actual in evaluate("host-composition.nix", profiles, args.selected, args.batch_size):
        declared = actual["host"]
        laptop = declared["formFactor"] == "laptop"
        is_dell = declared["model"] == "dell-xps-9350"
        gnome = declared["desktop"] == "gnome"
        assert actual["environment"]["FINITE_FORM_FACTOR"] == declared["formFactor"]
        assert actual["environment"]["FINITE_CPU_VENDOR"] == declared["cpu"]
        assert actual["environment"]["FINITE_HARDWARE"] == ("dell-xps-9350-intel" if is_dell else "generic-x86_64")
        assert actual["environment"]["FINITE_HOST_GPUS"] == ",".join(declared["gpus"])
        markers = {"FINITE_GPU_" + gpu.upper().replace("-", "_") for gpu in declared["gpus"]}
        assert {key for key in actual["environment"] if key.startswith("FINITE_GPU_")} == markers
        assert actual["environment"]["FINITE_HOST_DESKTOP"] == declared["desktop"]
        if laptop:
            policy = configparser.ConfigParser(interpolation=None)
            policy.read_string(actual["appMemoryPolicy"])
            assert policy["Slice"]["MemoryHigh"] == "75%"
            assert policy["Slice"]["MemoryMax"] == "82%"
            assert "MemorySwapMax" not in policy["Slice"]
            assert policy["Slice"]["ManagedOOMMemoryPressure"] == "kill"
            assert policy["Slice"]["ManagedOOMMemoryPressureLimit"] == "40%"
            assert policy["Slice"]["ManagedOOMMemoryPressureDurationSec"] == "15s"
            assert policy["Slice"]["ManagedOOMSwap"] == "kill"
        else:
            assert actual["appMemoryPolicy"] is None
        assert actual["batteryPercentage"] is (True if laptop and gnome else None)
        assert actual["dconfBus"] == ({"before": ["dconfSettings"], "after": ["linkGeneration"]}
                                       if laptop and gnome else None)
        assert ("finite-dell-xps-9350-panel" in actual["services"]) == (is_dell and gnome)
        assert (GNOME_PORTAL in actual["files"]) == gnome
        assert actual["launcherProfile"] is None
        assert {"linkGeneration", "installPackages"}.issubset(actual["refreshAfter"])
        extension_manager = "host" if value["foundation"] == "bluefin-gnomeos" else "nix"
        assert actual["desktopProviders"]["extension-manager"] == (extension_manager if gnome else None)
        assert actual["desktopProviders"]["refine"] == ("nix" if gnome else None)
        assert actual["preparation"] == (value["foundation"] in ("bluefin", "bluefin-dx", "finite"))
        assert actual["determinateModule"] == (value["foundation"] == "finite")
        assert actual["gnomeosModule"] == (value["foundation"] == "bluefin-gnomeos")
        if name == "bluefin-gnomeos-desktop":
            assert actual["hostNix"]
            assert actual["desktopProviders"]["ghostty"] == "host"
            assert actual["hostDeclarations"] == [
                "host:devcontainer", "host:distroshelf", "host:extension-manager", "host:firefox",
                "host:ghostty", "host:ignition", "host:just", "host:mission-center",
            ]
            assert not any("ghostty" in package for package in actual["packageNames"])
            assert "ghostty/config.ghostty" not in actual["files"]
            assert {"podman-compose", "uv"}.issubset(actual["packageNames"])
            assert {"devcontainer", "distroshelf", "gnome-extension-manager", "firefox",
                    "ignition", "just", "mission-center"}.isdisjoint(actual["packageNames"])
        if name in ("bazzite-desktop", "bazzite-hybrid"):
            assert actual["desktopProviders"]["steam"] == actual["desktopProviders"]["lutris"] == "host"
            assert actual["hostDeclarations"] == ["host:lutris", "host:steam"]
            assert not any(package.startswith(("steam", "lutris")) for package in actual["packageNames"])
        host_tools = value["foundation"] == "bluefin-gnomeos"
        assert actual["baseTools"] == {
            "gitConfig": True, "gitFromHost": host_tools,
            "manPages": True, "manFromHost": host_tools,
            "mimeIndex": True, "mimeFromHost": host_tools,
        }
        assert "foundation-bootloader" in actual["bootloaderActivation"]
        assert actual["dellGrubActivation"] is None
        assert (actual["dellGrubOptIn"] is not None) == is_dell
        if is_dell:
            assert "foundationBootloader" in actual["dellGrubOptInAfter"]
            assert '"$foundation_bootloader" == grub' in actual["dellGrubOptIn"]
            assert "install --dry-run" in actual["dellGrubOptIn"]
        assert "wireplumber/wireplumber.conf.d/50-finite-dell-ipu7.conf" not in actual["files"]
        assert actual["ipu7Activation"] is None
        assert "foundation-ipu7-browsers" in actual["services"]
        assert actual["ipu7BrowserUnit"]["ConditionPathExistsGlob"] == [
            f"|/sys/bus/pci/drivers/{driver}/????:??:??.?" for driver in ("intel-ipu7", "ipu7")
        ]
        assert "_browsers.py" in actual["ipu7BrowserActivation"]
        assert "sudo" not in actual["ipu7BrowserActivation"]
        assert ("--chrome" in actual["ipu7BrowserActivation"]) == ("google-chrome" in actual["packageNames"])
        assert ("--firefox" in actual["ipu7BrowserActivation"]) == ("firefox" in actual["packageNames"])
        assert not actual["ipu7BrowserOptOut"]
        assert (actual["ipu7OptIn"] is not None) == declared["camera"]
        if declared["camera"]:
            assert "install --dry-run" in actual["ipu7OptIn"]
        assert not any(any(word in service for word in ("fprint", "tuned", "tlp", "lid-switch")) for service in actual["services"])
        assert not {"DRI_PRIME", "LIBVA_DRIVER_NAME", "LD_LIBRARY_PATH"}.intersection(actual["environment"])
        assert actual["graphics"] == "nix-system-graphics" and actual["gpu"] is False
        assert actual["firefox"] is None
        assert ("firefox" in actual["packageNames"]) == (not actual["gnomeosModule"])
        assert actual["stateVersion"] == "26.05"
        assert actual["catalog"]["gpus"] == ["intel-integrated", "intel-discrete", "amd-integrated", "amd-discrete", "nvidia-discrete"]
        if name == "workstation":
            assert declared["fingerprint"] is True and actual["environment"]["FINITE_HOST_FINGERPRINT"] == "1"
        print(f"Host {name}: selected aspects, laptop/model isolation, camera recipe and graphics ownership passed", flush=True)


if __name__ == "__main__":
    main()
