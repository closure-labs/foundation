"""Verify a stable Nami release and update the Linux x86_64 Foundation pin."""
import argparse
import base64
import hashlib
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = 'https://namios.dev/releases'
# Release keys shipped with Nami 0.50.0 and https://namios.dev/install.
# Key rotation requires review. Never get trust roots from the download.
KEYS = {
    'tray-3': '2mdy3XffXu9eaNi6oBseLBb0/wLipqSmsWduhkaaU84=',
    'tray-2': 'uHz+KI06voKMb/xTAfd9nd4d8y008M5x5xWFy/pbpIs=',
}


def version_tuple(version):
    parts = version.split('.')
    if len(parts) != 3 or any(not re.fullmatch(r'0|[1-9][0-9]{0,8}', p) for p in parts):
        raise ValueError('Expected a stable Nami version')
    return tuple(map(int, parts))


def fetch(path, limit=1024 * 1024):
    data = subprocess.check_output(['curl', '--disable', '--fail', '--silent', '--show-error',
                                    '--location', '--proto', '=https', '--max-time', '120',
                                    '--max-filesize', str(limit), f'{ROOT}/{path}'])
    if not data or len(data) > limit:
        raise ValueError(f'Unexpected size for {path}')
    return data


def latest():
    version = fetch('latest', 64).decode('ascii').strip()
    version_tuple(version)
    return version


def verify(checksums, signatures):
    # Match Nami's signed checksum context. OpenSSL takes a DER Ed25519 public key.
    for line in signatures.decode('ascii').splitlines():
        signer, _, signature = line.partition(':')
        if signer not in KEYS:
            continue
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'key').write_bytes(bytes.fromhex('302a300506032b6570032100')
                                         + base64.b64decode(KEYS[signer], validate=True))
            (folder / 'sig').write_bytes(base64.b64decode(signature, validate=True))
            message = 'tray-catalog-v1:' + hashlib.sha256(checksums).hexdigest()
            (folder / 'message').write_bytes(message.encode('ascii'))
            subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-keyform', 'DER',
                            '-inkey', 'key', '-rawin', '-in', 'message', '-sigfile', 'sig'],
                           cwd=folder, check=True, stdout=subprocess.DEVNULL)
        return
    raise ValueError('No trusted Nami release signature')


def archive(version):
    version_tuple(version)
    name = f'nami-{version}-x86_64-linux.tar.gz'
    checksums = fetch(f'{version}/SHA256SUMS')
    verify(checksums, fetch(f'{version}/SHA256SUMS.sig'))
    matches = re.findall(r'^([0-9a-f]{64})  ' + re.escape(name) + '$',
                         checksums.decode('ascii'), re.MULTILINE)
    if len(matches) != 1:
        raise ValueError('Expected one signed Linux x86_64 checksum')
    data = fetch(f'{version}/{name}', 128 * 1024 * 1024)
    if hashlib.sha256(data).hexdigest() != matches[0]:
        raise ValueError('Nami archive checksum mismatch')
    return data


def sri(data):
    return 'sha256-' + base64.b64encode(hashlib.sha256(data).digest()).decode('ascii')


def update(pin, version=None, digest=None):
    if pin.is_symlink() or not pin.is_file():
        raise ValueError('Expected a regular package definition')
    original = pin.read_text()
    if 'https://namios.dev/releases/' not in original or '-x86_64-linux.tar.gz"' not in original:
        raise ValueError('Unexpected Nami release source')
    old, = re.findall(r'^  version = "([^"]+)";$', original, re.MULTILINE)
    old_hash, = re.findall(r'^    hash = "(sha256-[A-Za-z0-9+/]{43}=)";$', original, re.MULTILINE)
    if (version is None) != (digest is None):
        raise ValueError('Supply both verified outputs or neither')
    if version is None:
        version = latest()
    if version_tuple(version) < version_tuple(old):
        raise ValueError('Refusing Nami downgrade')
    if digest is None:
        digest = old_hash if version == old else sri(archive(version))
    if not re.fullmatch(r'sha256-[A-Za-z0-9+/]{43}=', digest):
        raise ValueError('Invalid Nami SHA-256')
    if version == old:
        if digest != old_hash:
            raise ValueError('Refusing same-version replacement')
        return False, version, digest
    updated = original.replace(f'  version = "{old}";', f'  version = "{version}";', 1)
    updated = updated.replace(f'    hash = "{old_hash}";', f'    hash = "{digest}";', 1)
    pin.write_text(updated)
    return True, version, digest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pin', type=Path)
    parser.add_argument('--version')
    parser.add_argument('--hash')
    args = parser.parse_args()
    changed, version, digest = update(args.pin, args.version, args.hash)
    print(f'changed={str(changed).lower()}\nversion={version}\nhash={digest}')
