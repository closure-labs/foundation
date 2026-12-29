"""Remove only links from the retired Home Manager launcher integration."""
from pathlib import Path
import sys


def cleanup(data):
    source = data / "foundation/gnome-profile/share/applications"
    for entry in (data / "applications").glob("*.desktop"):
        if entry.is_symlink() and entry.readlink() == source / entry.name:
            entry.unlink()


if __name__ == "__main__":
    cleanup(Path(sys.argv[1]))
