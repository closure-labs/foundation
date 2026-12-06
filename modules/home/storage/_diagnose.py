"""Report the filesystem containing the current home and the Nix store."""

import argparse
import json
import os
from pathlib import Path
import re
import stat
import subprocess


SUMMARIES = {
    "shared-btrfs-subvolume": "Home and the Nix store are on the same Btrfs subvolume.",
    "separate-btrfs-subvolumes": "Home and the Nix store are on different subvolumes of the same Btrfs filesystem.",
    "separate-btrfs-filesystems": "Home and the Nix store are on different Btrfs filesystems.",
    "not-btrfs": "At least one path is on a filesystem other than Btrfs.",
    "missing-path": "At least one path is missing.",
    "indeterminate": "The storage layout could not be determined.",
}
PUBLIC_FILESYSTEM_TYPES = frozenset({
    "btrfs", "cifs", "ext2", "ext3", "ext4", "f2fs", "nfs", "nfs4", "overlay", "tmpfs", "xfs", "zfs",
})


def capture(*command):
    try:
        result = subprocess.run(command, check=True, capture_output=True, text=True, timeout=10)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() or f"exited with status {error.returncode}"
        raise ValueError(f"{command[0]} failed ({detail})") from error
    except subprocess.TimeoutExpired as error:
        raise ValueError(f"{command[0]} timed out") from error
    return result.stdout


def subvolume_id(value):
    if re.fullmatch(r"[1-9][0-9]{0,19}", value) and int(value) <= 2**64 - 1:
        return int(value)
    return None


def mount_info(path):
    raw = capture(
        "findmnt", "--kernel", "--json", "--list", "--target", str(path),
        "--output", "TARGET,SOURCE,FSTYPE,OPTIONS,MAJ:MIN",
    )
    try:
        filesystems = json.loads(raw)["filesystems"]
        if not isinstance(filesystems, list) or len(filesystems) != 1:
            raise ValueError
        entry = filesystems[0]
        target, source, filesystem, options = (entry[key] for key in ("target", "source", "fstype", "options"))
        if not all(isinstance(value, str) and value for value in (target, source, filesystem, options)):
            raise ValueError
        if not Path(target).is_absolute() or not path.is_relative_to(target):
            raise ValueError
        device = entry.get("maj:min")
        if not isinstance(device, str) or not re.fullmatch(r"[0-9]+:[0-9]+", device) or device == "0:0":
            device = None
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError("findmnt did not identify a single containing mount") from error
    # Btrfs escapes commas in paths. Preserve the original mount options as text.
    ids = re.findall(r"(?:^|,)subvolid=([0-9]+)(?=,|$)", options) if filesystem == "btrfs" else []
    return {
        "target": target, "source": source, "filesystem": filesystem, "options": options,
        "device": device, "mountSubvolumeId": subvolume_id(ids[0]) if len(ids) == 1 else None,
    }


def space_info(path):
    stats = os.statvfs(path)
    block_size = stats.f_frsize or stats.f_bsize
    return {
        "totalBytes": stats.f_blocks * block_size,
        "usedBytes": (stats.f_blocks - stats.f_bfree) * block_size,
        "freeBytes": stats.f_bfree * block_size,
        "availableBytes": stats.f_bavail * block_size,
    }


def inspect_path(path):
    result = {
        "path": str(path), "resolvedPath": None, "status": "indeterminate",
        "mount": None, "subvolumeId": None, "space": None, "errors": [],
    }
    errors = result["errors"]
    try:
        resolved = path.resolve(strict=True)
        original = resolved.stat()
        if not stat.S_ISDIR(original.st_mode):
            raise ValueError("The path is not a directory")
    except (FileNotFoundError, NotADirectoryError):
        return {**result, "status": "missing"}
    except (OSError, RuntimeError, ValueError) as error:
        errors.append(str(error))
        return result

    result.update(resolvedPath=str(resolved), status="present")
    try:
        result["mount"] = mount_info(resolved)
    except (OSError, ValueError) as error:
        errors.append(str(error))

    if result["mount"] and result["mount"]["filesystem"] == "btrfs":
        try:
            # Mount options describe the mount root, which may contain nested subvolumes.
            number = subvolume_id(capture("btrfs", "inspect-internal", "rootid", str(resolved)).strip())
            if number is None:
                raise ValueError("btrfs did not report the directory's subvolume ID")
            result["subvolumeId"] = number
        except (OSError, ValueError) as error:
            errors.append(str(error))

    try:
        result["space"] = space_info(resolved)
    except OSError as error:
        errors.append(str(error))

    try:
        current = path.stat()
        if not os.path.samestat(original, current):
            raise ValueError("The path changed while inspecting its storage")
    except (FileNotFoundError, NotADirectoryError):
        result.update(resolvedPath=None, status="missing", mount=None, subvolumeId=None, space=None)
    except (OSError, ValueError) as error:
        result.update(status="indeterminate", mount=None, subvolumeId=None, space=None)
        errors.append(str(error))
    return result


def shared_btrfs_filesystem(home, store):
    mounts = (home["mount"], store["mount"])
    if not all(mount and mount["filesystem"] == "btrfs" and mount["device"] for mount in mounts):
        return None
    # Kernel mount information reports the superblock device. Bind aliases
    # and Btrfs subvolumes can share this ID while displaying different sources.
    return mounts[0]["device"] == mounts[1]["device"]


def classify(home, store):
    if "missing" in (home["status"], store["status"]):
        return "missing-path"
    mounts = (home["mount"], store["mount"])
    if any(mount and mount["filesystem"] != "btrfs" for mount in mounts):
        return "not-btrfs"
    shared_filesystem = shared_btrfs_filesystem(home, store)
    if shared_filesystem is None:
        return "indeterminate"
    if not shared_filesystem:
        return "separate-btrfs-filesystems"
    if None in (home["subvolumeId"], store["subvolumeId"]):
        return "indeterminate"
    if home["subvolumeId"] != store["subvolumeId"]:
        return "separate-btrfs-subvolumes"
    return "shared-btrfs-subvolume"


def diagnose(home, store=Path("/nix/store")):
    home_info = inspect_path(home)
    store_info = inspect_path(store)
    return {
        "schema": 1, "status": classify(home_info, store_info), "home": home_info, "store": store_info,
        "sharedBtrfsFilesystem": shared_btrfs_filesystem(home_info, store_info),
    }


def redact_path(info):
    mount = None
    if source := info["mount"]:
        filesystem = source["filesystem"]
        mount = {
            "target": None, "source": None, "options": None, "device": None, "mountSubvolumeId": None,
            # FUSE filesystems can report a caller-supplied subtype.
            "filesystem": filesystem if filesystem in PUBLIC_FILESYSTEM_TYPES else "other",
        }
    return {
        "path": None, "resolvedPath": None, "status": info["status"],
        "mount": mount, "subvolumeId": None, "space": info["space"],
        "errors": ["Some storage details were unavailable."] if info["errors"] else [],
    }


def redact_report(report):
    return {
        "schema": report["schema"], "status": report["status"], "redacted": True,
        "home": redact_path(report["home"]), "store": redact_path(report["store"]),
        "sharedBtrfsFilesystem": report["sharedBtrfsFilesystem"],
    }


def format_space(space):
    available = space["availableBytes"] / 2**30
    total = space["totalBytes"] / 2**30
    used = space["usedBytes"] / 2**30
    return f"{available:.1f} GiB available of {total:.1f} GiB ({used:.1f} GiB used)"


def human_report(report):
    lines = [SUMMARIES[report["status"]]]
    if report.get("redacted"):
        lines.insert(0, "Redacted storage report")
    if report["status"] == "shared-btrfs-subvolume":
        lines.append("A snapshot of this subvolume can retain Nix store blocks after garbage collection.")
    shared_filesystem = report["sharedBtrfsFilesystem"]
    if shared_filesystem:
        readings = [info["space"] for info in (report["home"], report["store"]) if info["space"]]
        if readings:
            space = min(readings, key=lambda reading: reading["availableBytes"])
            lines.append(f"Shared Btrfs filesystem space {format_space(space)}")
            if len(readings) == 2 and readings[0]["availableBytes"] != readings[1]["availableBytes"]:
                lines.append("Home and the Nix store reported different available space. Showing the lower reading.")
        else:
            lines.append("Shared Btrfs filesystem space is unavailable.")
    for label, info in (("Home", report["home"]), ("Nix store", report["store"])):
        path = info["path"]
        if info["resolvedPath"] and info["resolvedPath"] != path:
            path += f" → {info['resolvedPath']}"
        lines.append(f"{label} ({path})" if path else label)
        if info["status"] == "missing":
            lines.append("  Path is missing.")
        if mount := info["mount"]:
            if mount["target"] is None:
                lines.append(f"  Filesystem type {mount['filesystem']}")
            else:
                lines.append(f"  {mount['filesystem']} on {mount['target']} from {mount['source']}")
            if info["subvolumeId"] is not None:
                lines.append(f"  Btrfs subvolume ID {info['subvolumeId']}")
            if mount["mountSubvolumeId"] is not None and mount["mountSubvolumeId"] != info["subvolumeId"]:
                lines.append(f"  Enclosing mount subvolume ID {mount['mountSubvolumeId']}")
            if mount["options"] is not None:
                lines.append(f"  Mount options {mount['options']}")
        if not shared_filesystem and info["space"]:
            lines.append(f"  Filesystem space {format_space(info['space'])}")
        lines.extend(f"  {error}" for error in info["errors"])
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Print versioned JSON with sizes in bytes")
    parser.add_argument("--redact", action="store_true", help="Omit identifying storage details for support")
    args = parser.parse_args(argv)
    try:
        home = Path.home()
    except RuntimeError as error:
        detail = "" if args.redact else f" ({error})"
        parser.exit(2, f"Cannot locate the home directory{detail}.\n")
    report = diagnose(home)
    if args.redact:
        report = redact_report(report)
    print(json.dumps(report, indent=2) if args.json else human_report(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
