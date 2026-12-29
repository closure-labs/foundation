"""Choose an approved host login shell for the account running activation."""
import os
from pathlib import Path
import pwd
import subprocess
import sys


SHELLS = Path("/etc/shells")
CHSH = (Path("/run/wrappers/bin/chsh"), Path("/usr/bin/chsh"), Path("/bin/chsh"))


def executable(path):
    return path.is_absolute() and path.is_file() and os.access(path, os.X_OK)


def select_shell(username, name, *, check=False):
    uid = os.getuid()
    account = pwd.getpwuid(uid)
    if not uid or uid != os.geteuid() or account.pw_name != username:
        raise ValueError("Apply as the desktop account named in the profile, without sudo.")

    for line in SHELLS.read_text().splitlines():
        path = Path(line.partition("#")[0].strip())
        if path.name == name and executable(path):
            break
    else:
        raise ValueError(
            f"'{name}' needs an executable entry in /etc/shells. Ask an administrator to install "
            "the host shell and register its absolute path, or set foundation.defaultShell = null."
        )

    # Keep the spelling registered by the host. /bin and /usr/bin often
    # point at the same directory, but sh and bash use distinct login modes.
    current = Path(account.pw_shell)
    if current.name == name and current.exists() and current.samefile(path):
        return
    chsh = next((candidate for candidate in CHSH if executable(candidate)), None)
    if chsh is None:
        raise ValueError("Install the host's chsh utility to change your login shell.")
    if check:
        return
    print(f"Changing your login shell to {path}. The host may ask for your password.", flush=True)
    # Never pass a target account or elevate. Let the host enforce PAM policy.
    subprocess.run([chsh, "-s", path], check=True)
    print("Sign out and back in to use your new login shell.")


if __name__ == "__main__":
    try:
        select_shell(sys.argv[1], sys.argv[2], check=sys.argv[3:] == ["--check"])
    except subprocess.CalledProcessError:
        sys.exit("chsh failed. Retry foundation home apply in a terminal and check the host's account policy.")
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"Foundation login shell: {error}")
