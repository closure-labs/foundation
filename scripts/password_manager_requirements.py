"""Offer the packaged 1Password bridge before activating a reviewed generation."""
import grp
import hashlib
import json
import os
import re
import shlex
import stat
import subprocess
import sys
from pathlib import Path


STORE = re.compile(r"/nix/store/[a-z0-9]{32}-[A-Za-z0-9+._?=-]+")
HEX = re.compile(r"[a-f0-9]{64}")
HOST_ROOT = Path("/var/lib/finite/password-managers/1password")
INSTALLER = Path(__file__).resolve().with_name("password-manager-setup")
PYTHON = "/usr/bin/python3"
SUDO = "/usr/bin/sudo"
WITHOUT_BROWSER = "foundation-no-1password-browser"


def read_requirement(activation):
    path = Path(activation) / "foundation-password-managers.json"
    if not path.exists() and not path.is_symlink():
        return None
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Password-manager host requirement must be a regular JSON file")
    if info.st_size > 16384:
        raise ValueError("Password-manager host requirement is oversized")
    def unique_object(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate password-manager requirement field")
            result[key] = value
        return result
    value = json.loads(path.read_text(), object_pairs_hook=unique_object)
    keys = {"schema", "manager", "package", "helper", "helperSha256", "wrapper",
            "wrapperSha256", "hostPath"}
    if not isinstance(value, dict) or set(value) != keys or type(value["schema"]) is not int or value["schema"] != 1 or value["manager"] != "1password":
        raise ValueError("Unsupported password-manager host requirement")
    if any(not isinstance(value[key], str) for key in keys - {"schema"}):
        raise ValueError("Invalid password-manager host requirement")
    if not STORE.fullmatch(value["package"]):
        raise ValueError("Password-manager package must be an immutable store output")
    for key, suffix in (("helper", "/share/1password/1Password-BrowserSupport"),
                        ("wrapper", "/bin/1Password-BrowserSupport")):
        if not value[key].endswith(suffix) or not STORE.fullmatch(value[key][:-len(suffix)]):
            raise ValueError("Invalid password-manager helper or wrapper path")
    if not all(HEX.fullmatch(value[key]) for key in ("helperSha256", "wrapperSha256")):
        raise ValueError("Invalid password-manager content hash")
    wrapper_output = Path(value["wrapper"]).parents[1].name
    if value["hostPath"] != str(HOST_ROOT / wrapper_output / "1Password-BrowserSupport"):
        raise ValueError("Invalid password-manager host destination")
    return value


def _trusted(path, *, directory=False):
    info = path.lstat()
    expected = stat.S_ISDIR if directory else stat.S_ISREG
    # Standard Nix stores are root-owned, sticky and build-group-writable.
    # Sticky ownership protects root-owned entries; every object below the
    # store still requires non-writable directories and administrator ownership.
    sticky_store = directory and path == Path("/nix/store") and info.st_mode & stat.S_ISVTX
    if not expected(info.st_mode) or info.st_uid != 0 or (info.st_mode & 0o022 and not sticky_store):
        raise ValueError("Password-manager artifact has unsafe ownership, type, or permissions")
    return info


def _parents(path):
    for parent in path.parents:
        _trusted(parent, directory=True)


def _package_helper(package):
    """Resolve only root-owned package aliases confined to the immutable store."""
    store = Path("/nix/store")
    path = package / "share/1password/1Password-BrowserSupport"
    for _ in range(40):
        try:
            parts = path.relative_to(store).parts
        except ValueError as error:
            raise ValueError("Password-manager package alias escapes the Nix store") from error
        _parents(store)
        _trusted(store, directory=True)
        current = store
        for index, part in enumerate(parts):
            current /= part
            info = current.lstat()
            if stat.S_ISLNK(info.st_mode):
                if info.st_uid != 0:
                    raise ValueError("Password-manager package alias is not root-owned")
                target = current.readlink()
                if not target.is_absolute():
                    target = current.parent / target
                path = Path(os.path.normpath(str(target.joinpath(*parts[index + 1:]))))
                break
            _trusted(current, directory=index < len(parts) - 1)
        else:
            return current
    raise ValueError("Too many password-manager package aliases")


def _check_sources(value):
    package = Path(value["package"])
    _parents(package)
    _trusted(package, directory=True)
    helper = Path(value["helper"])
    if _package_helper(package) != helper:
        raise ValueError("Selected password-manager package and helper do not match")
    for name in ("helper", "wrapper"):
        source = Path(value[name])
        _parents(source)
        info = _trusted(source)
        if not info.st_mode & 0o111:
            raise ValueError("Password-manager source is not executable")
        if hashlib.sha256(source.read_bytes()).hexdigest() != value[name + "Sha256"]:
            raise ValueError("Password-manager source content differs from this generation")


def check_host_requirements(activation):
    value = read_requirement(activation)
    if value is None:
        return
    destination = Path(value["hostPath"])
    try:
        group = grp.getgrnam("onepassword").gr_gid
        if group <= 1000:
            raise ValueError("The onepassword identity group GID must be larger than 1000")
        _check_sources(value)
        _parents(destination)
        info = _trusted(destination)
        if os.statvfs(destination).f_flag & (os.ST_NOSUID | os.ST_NOEXEC):
            raise ValueError("The browser helper requires an executable mount that supports setgid")
        if info.st_gid != group or stat.S_IMODE(info.st_mode) != 0o2755:
            raise ValueError("Host helper ownership or permissions differ from the approved requirement")
        if hashlib.sha256(destination.read_bytes()).hexdigest() != value["wrapperSha256"]:
            raise ValueError("Host helper content differs from this generation")
    except (OSError, KeyError, ValueError) as error:
        raise ValueError(
            f"1Password needs a verified browser helper. {error}. "
            "Run foundation home apply in a terminal to review the installation, or set "
            "foundation.passwordManagers.onePassword.enable = false to use 1Password without browser integration."
        ) from error


def _immutable(path):
    if not STORE.fullmatch(str(path)):
        raise ValueError("Expected an immutable Nix store output")
    _parents(path)
    _trusted(path, directory=True)


def _review(activation, value):
    # The trusted program comes from the running Foundation command's store
    # closure. A generation supplies data only, never a program for sudo.
    bundle = INSTALLER.parents[1]
    _immutable(bundle)
    if not bundle.name.endswith("-foundation-helper-source") or INSTALLER.parent.name != "scripts":
        raise ValueError("Install using the packaged Foundation command")
    _parents(INSTALLER)
    _trusted(INSTALLER)
    request = (activation / "foundation-password-managers.json").resolve(strict=True)
    if not STORE.fullmatch(str(request)) or not request.name.endswith("-foundation-password-managers.json"):
        raise ValueError("Expected an immutable 1Password requirement from the Foundation flake")
    _parents(request)
    _trusted(request)
    # Validate the package, both digests, ELF targets and fixed destination
    # without privileges. The installer repeats those checks as root.
    program = [PYTHON, "-I", str(INSTALLER)]
    args = ["--requirement", str(request)]
    inspected = subprocess.run([*program, "inspect", *args], check=True, text=True, stdout=subprocess.PIPE)
    if json.loads(inspected.stdout) != value:
        raise ValueError("The reviewed 1Password requirement changed")
    return [SUDO, "--", *program, "install", *args,
            "--approve-package", value["package"],
            "--approve-helper-sha256", value["helperSha256"],
            "--approve-wrapper-sha256", value["wrapperSha256"]]


def _confirm(command, graphical):
    message = (
        "The 1Password browser helper lets supported browser extensions connect to the desktop app "
        "to unlock and fill passwords. Yes requires sudo to install a versioned system wrapper "
        "with the dedicated onepassword group. No keeps the app without browser integration "
        "for this activation. "
        + ("Yes opens a terminal for sudo. " if graphical else "")
        + "\n\nReview the package and hashes before approving this command.\n"
        + shlex.join(command)
    )
    if graphical:
        result = subprocess.run([os.environ["FOUNDATION_DIALOG_ZENITY"], "--question", "--no-markup",
                                 "--default-cancel", "--title=Install 1Password browser helper?",
                                 "--ok-label=Yes, use sudo", "--cancel-label=No", "--width=620",
                                 "--text=" + message])
        if result.returncode not in (0, 1):
            raise ValueError("Unable to confirm 1Password setup. Run foundation home apply in a terminal.")
        return result.returncode == 0
    print(message, file=sys.stderr)
    while True:
        print("Install the 1Password browser helper? [y/N] ", file=sys.stderr, end="", flush=True)
        response = sys.stdin.readline()
        if not response:
            raise ValueError("1Password setup cancelled before activation")
        answer = response.strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("", "n", "no"):
            return False
        print("Enter y or n.", file=sys.stderr)


def _without_browser(activation):
    variant = activation / "specialisation" / WITHOUT_BROWSER
    if not variant.is_symlink():
        raise ValueError("This generation lacks the standalone app option. "
                         "Set foundation.passwordManagers.onePassword.enable = false and apply again.")
    selected = variant.resolve(strict=True)
    _immutable(selected)
    if not (selected / "activate").is_file() or read_requirement(selected) is not None:
        raise ValueError("Invalid standalone 1Password generation")
    return selected


def select_browser_helper(activation, *, configure=False):
    """Return the exact generation to prepare and switch to, before any profile writes."""
    generation = Path(activation)
    value = read_requirement(generation)
    if value is None:
        return activation
    destination = Path(value["hostPath"])
    # Existing versions, including damaged ones, are checked by the normal
    # preflight. Never ask sudo to repair or overwrite an existing object.
    if destination.exists() or destination.is_symlink():
        return activation
    terminal = sys.stdin.isatty() and sys.stderr.isatty()
    graphical = (not terminal and configure and os.environ.get("FOUNDATION_CONFIGURE_DIALOG") == "1"
                 and bool(os.environ.get("WAYLAND_DISPLAY")))
    if not terminal and not graphical:
        return activation  # Unattended preparation keeps the original fail-closed check.
    _immutable(generation)
    command = _review(generation, value)
    if not _confirm(command, graphical):
        return _without_browser(generation)
    # Sudo owns the authentication conversation. The graphical configurator
    # has no TTY, so open one only for this command and wait for it to exit.
    if graphical:
        command = [os.environ["FOUNDATION_DIALOG_TERMINAL"], "--config=/dev/null",
                   "--title=1Password browser helper — sudo", "--", *command]
    subprocess.run(command, check=True, cwd="/")
    if read_requirement(generation) != value:
        raise ValueError("1Password requirement changed during installation")
    check_host_requirements(generation)
    return activation
