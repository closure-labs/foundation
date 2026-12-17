"""Expose profile desktop IDs in the directory watched by the running GNOME session."""
import os
from pathlib import Path
import sys


def refresh(data, enabled):
    applications = data / "applications"
    source = data / "foundation/gnome-profile/share/applications"
    if not enabled and not applications.is_dir():
        return
    applications.mkdir(parents=True, exist_ok=True)
    wanted = {p.name for p in source.glob("*.desktop") if p.is_file()} if enabled else set()

    # Only manage links through our private profile alias. Respect local overrides,
    # including hidden entries and broken symlinks belonging to other tools.
    for entry in applications.glob("*.desktop"):
        if not entry.is_symlink() or entry.readlink() != source / entry.name:
            continue
        if entry.name not in wanted:
            entry.unlink()
        else:
            wanted.remove(entry.name)
            # The profile may have changed behind an unchanged desktop ID.
            os.utime(entry, follow_symlinks=False)

    for name in wanted:
        try:
            (applications / name).symlink_to(source / name)
        except FileExistsError:
            pass


if __name__ == "__main__":
    refresh(Path(sys.argv[1]), sys.argv[2] == "gnome")
