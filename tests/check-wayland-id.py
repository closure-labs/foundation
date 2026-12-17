"""Compare a fresh Wayland client's app IDs with its installed desktop filename."""
from pathlib import Path
import re
import sys

desktop = Path(sys.argv[1])
if desktop.suffix != ".desktop" or not desktop.is_file():
    sys.exit(f"Expected an installed .desktop file, got {desktop}")

# Consume the entire stream without storing or echoing unrelated protocol data.
pattern = re.compile(rb'->\s+xdg_toplevel[@#]\d+\.set_app_id\("([^"]+)"\)')
ids = {match[1].decode(errors="replace") for line in sys.stdin.buffer
       if (match := pattern.search(line))}
if not ids:
    sys.exit("No Wayland app ID observed. Start a fresh native Wayland instance.")
if ids != {desktop.stem}:
    sys.exit(f"{desktop.name} reported {sorted(ids)!r}, expected {desktop.stem!r}")
print(f"Wayland ID matches {desktop.name}")
