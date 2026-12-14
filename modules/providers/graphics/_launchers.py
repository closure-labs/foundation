"""Complete GNOME entries in Home Manager's buildEnv, never in the source packages."""
import configparser
from functools import cache
import gzip
import json
import os
from pathlib import Path
import shlex
import sys
import xml.etree.ElementTree as ET


def catalog(data, attributes):
    """Index the selected packages in Xinux's pinned AppStream data."""
    result = {}
    with gzip.open(data / "xmls/nixos_x86_64_linux.xml.gz") as stream:
        for _, component in ET.iterparse(stream):
            if component.tag != "component":
                continue
            key = component.findtext("pkgname")
            if key in attributes and component.get("type") == "desktop-application":
                desktop = component.findtext("launchable[@type='desktop-id']", "")
                if desktop.endswith(".desktop") and Path(desktop).name == desktop:
                    name = next((n.text for n in component.findall("name") if not n.attrib), None)
                    icon = component.findtext("icon[@type='cached']", "")
                    result.setdefault(key, {})[desktop] = (name, icon)
            component.clear()
    return result


def visible(entry):
    return (entry.get("Type") == "Application"
            and not any(entry.getboolean(k, False) for k in ("Hidden", "NoDisplay"))
            and "GNOME" in entry.get("OnlyShowIn", "GNOME").split(";")
            and "GNOME" not in entry.get("NotShowIn", "").split(";"))


def installed(profile, command):
    path = profile / "bin" / command  # Absolute paths stay absolute.
    return path.is_file() and os.access(path, os.X_OK)


def executable(app):
    package = Path(app["package"])
    if app["main"] and installed(package, app["main"]):
        return package / "bin" / app["main"]
    programs = [p for p in (package / "bin").glob("*") if installed(package, p.name)]
    if len(programs) == 1:
        return programs[0]
    if app["required"]:
        raise ValueError(f"Set meta.mainProgram for the graphical package {package}")


def desktop_file(source=None):
    desktop = configparser.ConfigParser(interpolation=None, strict=False, delimiters=("=",))
    desktop.optionxform = str
    if source:
        desktop.read(source)
    else:
        desktop["Desktop Entry"] = {"Type": "Application", "OnlyShowIn": "GNOME;"}
    return desktop


def write_entry(profile, dest, desktop):
    # buildEnv may link a whole directory when there is only one contributor.
    for directory in (profile / "share", dest.parent):
        if directory.is_symlink():
            source = directory.resolve()
            directory.unlink()
            directory.mkdir()
            for child in source.iterdir():
                (directory / child.name).symlink_to(child)
        else:
            directory.mkdir(exist_ok=True)
    dest.unlink(missing_ok=True)
    with dest.open("w") as stream:
        desktop.write(stream, space_around_delimiters=False)


def launchers(profile, data, apps):
    share = profile / "share"
    directory = share / "applications"
    icons = [share / "pixmaps", share / "icons", *share.glob("icons/hicolor/*/apps")]

    def has_icon(icon):
        if not icon or Path(icon).is_absolute():
            return icon and Path(icon).is_file()
        return any((d / f"{icon}.{ext}").is_file() for d in icons for ext in ("svg", "png", "xpm"))

    @cache
    def metadata():
        return catalog(data, {app["attribute"] for app in apps.values()})

    for key, app in apps.items():
        sources = Path(app["package"]) / "share/applications"
        entries = {}
        for source in sources.glob("*.desktop"):
            try:
                desktop = desktop_file(source)
                if "Desktop Entry" in desktop and visible(desktop["Desktop Entry"]):
                    entries[source.name] = desktop
            except (configparser.Error, ValueError) as error:
                print(f"Skipping malformed desktop entry {source}: {error}", file=sys.stderr)

        # A suite may have several real launchers. AppStream IDs can be stale,
        # so only synthesize an entry if the package has no GNOME launcher.
        if not entries:
            matches = metadata().get(app["attribute"], {})
            if not app["required"] and not matches:
                continue
            filename = next(iter(matches), key + ".desktop")
            if (sources / filename).exists():
                filename = key + "-gnome.desktop"  # Preserve hidden handlers.
            if not (directory / filename).exists():
                entries[filename] = desktop_file()

        # Chrome ships both a reverse-DNS ID and a legacy alias. Preserve
        # both IDs for file associations, but show identical launchers once.
        seen = set()
        for filename, desktop in sorted(entries.items()):
            dest = directory / filename
            if dest.exists() and not dest.samefile(sources / filename):
                continue  # A higher-priority Home Manager entry won.
            entry = desktop["Desktop Entry"]
            try:
                command = shlex.split(entry.get("Exec", ""))
            except ValueError:
                command = []
            # A shell or env may come from the host outside Nix's sandbox.
            host = ("env", "sh", "bash", "/usr/bin/env", "/bin/sh")
            runnable = entry.getboolean("DBusActivatable", False) or (
                command and (command[0] in host or installed(profile, command[0])))
            try_exec = "TryExec" not in entry or installed(profile, entry["TryExec"])
            named = entry.get("Name") and entry["Name"] != dest.name and not (
                "." in dest.stem and entry["Name"] == dest.stem)
            icon = has_icon(entry.get("Icon"))
            identity = (entry.get("Name"), entry.get("Exec"))
            if all(identity) and identity in seen:
                entry["NoDisplay"] = "true"
                write_entry(profile, dest, desktop)
                continue
            seen.add(identity)
            if named and icon and runnable and try_exec and dest.exists():
                continue
            if not runnable or not try_exec:
                program = executable(app)
                if not program:
                    continue  # No unambiguous executable for this software selection.
                if not runnable:
                    # Keep URL/file field codes and the package's original quoting.
                    entry["Exec"] = entry["Exec"].replace(command[0], str(program), 1) if command else str(program)
                if not try_exec:
                    entry["TryExec"] = str(program)
            if not named or not icon:
                matches = metadata().get(app["attribute"], {})
                fallback = next(iter(matches.values())) if len(matches) == 1 else (None, None)
                name, cached = matches.get(filename, fallback)
                if not named:
                    entry["Name"] = app["label"] or name or key.replace("-", " ").title()
                if not icon:
                    local = next((i for i in (dest.stem, app["main"], key) if has_icon(i)), None)
                    images = (data / "icons/nixos" / size / Path(cached or "").name for size in ("128x128", "64x64"))
                    entry["Icon"] = local or next((str(p) for p in images if p.is_file()), "application-x-executable-symbolic")
            write_entry(profile, dest, desktop)


if __name__ == "__main__":
    profile, appstream, manifest = map(Path, sys.argv[1:])
    launchers(profile, appstream / "share/app-info", json.loads(manifest.read_text()))
