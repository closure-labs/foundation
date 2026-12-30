"""Seed browser-owned camera preferences only on machines with a bound IPU7."""
import argparse
import configparser
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import subprocess
import sys
import tempfile

# The isolated Python invocation includes just these two files in the store.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from _check import detected

FIREFOX = 'media.webrtc.camera.allow-pipewire'
CHROME = 'enable-webrtc-pipewire-camera'


def check_file(info):
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise ValueError('not an ordinary user-owned file')


def read(path):
    if not os.path.lexists(path):
        return None
    check_file(path.lstat())
    return path.read_bytes().decode()


def save(path, original, value, lock):
    if os.path.lexists(lock):
        raise BlockingIOError('browser is running')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(value.encode())
    try:
        if os.path.lexists(lock) or read(path) != original:
            raise BlockingIOError('profile changed during activation')
        if original is None:
            os.link(tmp.name, path)  # Never replace a newly created file.
        else:
            os.replace(tmp.name, path)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


def chrome_default(root):
    path = root / 'Local State'
    original = read(path)
    source = original if original is not None else '{}'
    data = json.loads(source)
    if not isinstance(data, dict) or not isinstance(data.get('browser', {}), dict):
        raise ValueError('unexpected Chrome local state')
    browser = data.get('browser', {})
    flags = browser.get('enabled_labs_experiments', [])
    if not isinstance(flags, list) or not all(isinstance(f, str) for f in flags):
        raise ValueError('unexpected Chrome experiments')
    if any(f.partition('@')[0] == CHROME for f in flags):
        return
    # Keep unrelated Chrome data (including escaped strings and numbers) byte-for-byte.
    value = json.dumps(CHROME + '@1')
    if 'enabled_labs_experiments' in browser:
        match, = re.finditer(r'"enabled_labs_experiments"\s*:\s*\[', source)
        insert = value + (',' if flags else '')
    elif 'browser' in data:
        match, = re.finditer(r'"browser"\s*:\s*\{', source)
        insert = '"enabled_labs_experiments":[' + value + ']' + (',' if browser else '')
    else:
        match = re.match(r'\s*\{', source)
        insert = '"browser":{"enabled_labs_experiments":[' + value + ']}' + (',' if data else '')
    updated = source[:match.end()] + insert + source[match.end():]
    data.setdefault('browser', {})['enabled_labs_experiments'] = [CHROME + '@1', *flags]
    if json.loads(updated) != data:
        raise ValueError('ambiguous Chrome preference location')
    save(path, original, updated, root / 'SingletonLock')


def firefox_default(profile):
    path = profile / 'prefs.js'
    original = read(path)
    if any(FIREFOX in (text or '') for text in (original, read(profile / 'user.js'))):
        return
    if os.path.lexists(profile / 'lock'):
        raise BlockingIOError('Firefox is running')
    line = f'user_pref("{FIREFOX}", true);\n'
    # Firefox uses both a lock symlink and a POSIX lock on .parentlock.
    fd = os.open(profile / '.parentlock', os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        check_file(os.fstat(fd))
        fcntl.lockf(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        before = original or ''
        save(path, original, before + ('\n' if before and not before.endswith('\n') else '') + line, profile / 'lock')
    finally:
        os.close(fd)


def new_firefox(root):
    # A normal, relative Firefox profile for the very first launch. Never
    # replace an existing registry or change a user's profile selection.
    root.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd = os.open(root, os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        # The login service and activation can overlap on the first switch.
        fcntl.flock(fd, fcntl.LOCK_EX)
        if os.path.lexists(root / 'profiles.ini'):
            return
        name = secrets.token_hex(8) + '.default'
        profile = root / name
        profile.mkdir(mode=0o700)
        firefox_default(profile)
        registry = ('[General]\nStartWithLastProfile=1\nVersion=2\n\n'
                    f'[Profile0]\nName=default\nIsRelative=1\nPath={name}\nDefault=1\n')
        save(root / 'profiles.ini', None, registry, profile / 'lock')
    finally:
        os.close(fd)


def firefox_profiles(root):
    profiles = {p.parent for pattern in ('*/prefs.js', 'Profiles/*/prefs.js') for p in root.glob(pattern)}
    # A registered first-run profile may have no prefs.js until Firefox exits.
    registry = configparser.ConfigParser(interpolation=None)
    try:
        registry.read_string(read(root / 'profiles.ini') or '')
    except (OSError, ValueError, configparser.Error):
        return profiles
    for section in registry.sections():
        entry = registry[section]
        if not re.fullmatch(r'Profile[0-9]+', section) or entry.get('IsRelative') != '1':
            continue
        path = Path(entry.get('Path', ''))
        if path.is_absolute() or '..' in path.parts or not path.parts:
            continue
        if (root / path).is_dir():
            profiles.add(root / path)
    return profiles


def configure(home, config, *, firefox, chrome, drivers=Path('/sys/bus/pci/drivers'),
              flatpaks=()):
    busy = set()
    if not detected(drivers):
        return busy

    def apply(directory, change):
        try:
            # Leave links to externally managed profiles alone.
            if directory.resolve() != home.resolve() / directory.relative_to(home):
                return
            change(directory)
        except BlockingIOError:
            busy.add(directory)
        except (OSError, ValueError, RuntimeError) as error:
            print(f'Leaving browser settings in {directory} unchanged: {error}', file=sys.stderr)

    apps = home / '.var/app'
    for root, selected in (
        (config / 'google-chrome', chrome),
        (apps / 'com.google.Chrome/config/google-chrome', 'com.google.Chrome' in flatpaks),
    ):
        if selected or (root / 'Local State').exists():
            apply(root, chrome_default)

    for base, xdg, selected in (
        (home, config, firefox),
        (apps / 'org.mozilla.firefox', apps / 'org.mozilla.firefox/config', 'org.mozilla.firefox' in flatpaks),
    ):
        roots = [xdg / 'mozilla/firefox', base / '.mozilla/firefox']
        profiles = set().union(*(firefox_profiles(root) for root in roots))
        for profile in profiles:
            apply(profile, firefox_default)
        if selected and not profiles and not any(os.path.lexists(root / 'profiles.ini') for root in roots):
            apply(roots[0], new_firefox)
    return busy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--firefox', action='store_true')
    parser.add_argument('--chrome', action='store_true')
    parser.add_argument('--wait-with', type=Path)
    args = parser.parse_args()
    home = Path.home()
    config = Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config')
    nami = home / '.local/state/nami/profile/bin'
    flatpaks = {app for app in ('org.mozilla.firefox', 'com.google.Chrome')
                for directory in (home / '.local/share/flatpak/app', Path('/var/lib/flatpak/app'))
                if (directory / app / 'current/active').exists()}
    while True:
        busy = configure(home, config, firefox=args.firefox or (nami / 'firefox').exists(),
                         chrome=args.chrome or (nami / 'google-chrome').exists(), flatpaks=flatpaks)
        if not busy:
            return 0
        if not args.wait_with:
            print('Quit the running browsers completely to finish setting IPU7 camera defaults.')
            return 75
        # Lock removal wakes the service. A timeout also covers the race
        # between noticing a busy profile and subscribing to its directory.
        result = subprocess.run([args.wait_with, '-qq', '-t', '30', '-e', 'delete,moved_from',
                                 '--include', '/(lock|SingletonLock)$', *busy])
        if result.returncode not in (0, 2):
            return 1


if __name__ == '__main__':
    sys.exit(main())
