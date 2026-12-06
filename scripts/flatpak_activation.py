"""Report completion of the existing managed user Flatpak service."""

import json
from pathlib import Path
import subprocess
import sys

from flatpak_reconcile import installed_refs


UNIT = "flatpak-managed-install.service"
STARTED = "ExecMainStartTimestampMonotonic"
FINISHED = "ExecMainExitTimestampMonotonic"


def unit_state(systemctl):
    fields = ("LoadState", "FragmentPath", "NeedDaemonReload", "Result", "ExecMainStatus", STARTED, FINISHED)
    result = subprocess.run(
        [systemctl, "--user", "show", UNIT, "--property=" + ",".join(fields)],
        check=True, capture_output=True, text=True, timeout=5,
    )
    return dict(line.split("=", 1) for line in result.stdout.splitlines() if "=" in line)


def start_time(state):
    return int(state.get(STARTED) or 0)


def check_completed(state):
    started = start_time(state)
    if state.get("LoadState") != "loaded" or not started or int(state.get(FINISHED) or 0) < started:
        raise ValueError("the managed Flatpak service has no completed execution")
    if state.get("Result") != "success" or state.get("ExecMainStatus") != "0":
        raise ValueError("the managed Flatpak service failed")


def check_expected_unit(state, expected_unit):
    if state.get("NeedDaemonReload") != "no" or Path(state["FragmentPath"]).resolve(strict=True) != Path(expected_unit):
        raise ValueError("the loaded Flatpak service differs from the active generation")


def finish_activation(systemctl, started_before, expected_unit):
    state = unit_state(systemctl)
    check_expected_unit(state, expected_unit)
    if start_time(state) <= started_before:
        # sd-switch may already have run the oneshot. Only start it when it
        # has not run during this activation.
        subprocess.run([systemctl, "--user", "start", UNIT], check=True, timeout=15 * 60)
        state = unit_state(systemctl)
        check_expected_unit(state, expected_unit)
    if start_time(state) <= started_before:
        raise ValueError("the managed Flatpak service did not run during activation")
    check_completed(state)


def verify_generation(systemctl, flatpak, manifest):
    if not manifest["enabled"]:
        return
    state = unit_state(systemctl)
    check_expected_unit(state, manifest["unit"])
    check_completed(state)
    if manifest["refs"]:
        missing = set(manifest["refs"]) - installed_refs(flatpak)
        if missing:
            raise ValueError("managed user Flatpak apps are missing: " + ", ".join(sorted(missing)))


def main(args):
    mode, systemctl, *rest = args
    try:
        if mode == "snapshot":
            print(start_time(unit_state(systemctl)))
        elif mode == "finish":
            started_before, expected_unit = rest
            finish_activation(systemctl, int(started_before), expected_unit)
        elif mode == "verify":
            generation, flatpak = rest
            manifest = json.loads((Path(generation) / "foundation-managed-flatpaks.json").read_text())
            if manifest.get("schema") != 1:
                raise ValueError("unsupported managed Flatpak manifest")
            verify_generation(systemctl, flatpak, manifest)
        else:
            raise ValueError("unknown Flatpak check")
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Managed Flatpak: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
