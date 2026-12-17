"""Offer the packaged Bitwarden policy without elevating the activation script."""
import hashlib
import os
from pathlib import Path
import shlex
import stat
import subprocess
import sys
import time

ACTION = "com.bitwarden.Bitwarden.unlock"
DEST = Path("/usr/local/share/polkit-1/actions/com.bitwarden.Bitwarden.policy")
# Reviewed vendor policy: auth_self for active sessions, no for inactive/other.
DIGEST = "e0e0be0cb7ead0007baff1ca6eace2906047e1bc9ab799854e72425b9d177577"
RELOAD = ["/usr/bin/sudo", "--", "/usr/bin/systemctl", "reload", "polkit.service"]


def registered():
    actions = subprocess.check_output(["/usr/bin/pkaction"], text=True, timeout=10)
    return ACTION in actions.splitlines()


def install_command(source):
    source = source.resolve(strict=True)
    if not source.is_relative_to("/nix/store") or source.name != DEST.name:
        raise ValueError("Expected Bitwarden's packaged policy")
    info = source.stat()
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022
            or info.st_size > 16384 or hashlib.sha256(source.read_bytes()).hexdigest() != DIGEST):
        raise ValueError("Bitwarden policy has changed or is untrusted. Review it before installing.")
    parent = DEST.parent.resolve()
    for directory in (parent, *parent.parents):
        if directory.exists():
            meta = directory.stat()
            if meta.st_uid != 0 or meta.st_mode & 0o022:
                raise ValueError("Unsafe polkit installation directory")
    if DEST.is_symlink() or DEST.exists():
        raise ValueError(f"Refusing to overwrite {DEST}. Check the host polkit configuration.")
    return ["/usr/bin/sudo", "--", "/usr/bin/install", "-D", "-o", "root", "-g", "root",
            "-m", "0644", "--", str(source), str(DEST)]


def offer(source):
    if registered():
        return
    terminal = sys.stdin.isatty() and sys.stderr.isatty()
    dialog = (os.environ.get("FOUNDATION_CONFIGURE_DIALOG") == "1"
              and os.environ.get("WAYLAND_DISPLAY") and os.environ.get("FOUNDATION_DIALOG_ZENITY")
              and os.environ.get("FOUNDATION_DIALOG_TERMINAL"))
    if not terminal and not dialog:
        print("Bitwarden system authentication is optional. Run an interactive switch to set it up.",
              file=sys.stderr)
        return
    command = install_command(source)
    message = ("Enable Bitwarden system authentication on this host? Sudo installs the policy "
               "and reloads polkit if needed. Each active user must authenticate as themselves. "
               "Declining keeps browser integration available.\n\n"
               + shlex.join(command) + "\n" + shlex.join(RELOAD))
    if not terminal:
        answer = subprocess.run([os.environ["FOUNDATION_DIALOG_ZENITY"], "--question",
                                 "--default-cancel", "--no-markup", "--title=Bitwarden authentication",
                                 "--ok-label=Review in terminal", "--cancel-label=Skip", "--text=" + message])
        if answer.returncode == 0:
            subprocess.run([dialog, "--config=/dev/null", "--title=Bitwarden authentication",
                            "--", sys.executable, "-I", __file__, str(source)], check=True,
                           env={**os.environ, "FOUNDATION_CONFIGURE_DIALOG": "0"})
        return

    print(message + "\nInstall Bitwarden policy? [y/N] ", end="", file=sys.stderr, flush=True)
    if sys.stdin.readline().strip().lower() not in ("y", "yes"):
        return
    if registered():
        return
    if install_command(source) != command:
        raise ValueError("The reviewed policy changed")
    subprocess.run(command, check=True)
    if not registered():
        subprocess.run(RELOAD, check=True)
    for _ in range(10):
        if registered():
            print("Bitwarden is ready. Enable Unlock with system authentication in account settings.",
                  file=sys.stderr)
            return
        time.sleep(0.2)
    raise ValueError("polkit did not register the installed Bitwarden action")


if __name__ == "__main__":
    try:
        offer(Path(sys.argv[1]))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f"Optional Bitwarden authentication setup skipped: {error}", file=sys.stderr)
