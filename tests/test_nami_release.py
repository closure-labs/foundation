"""Exercise the Nami resolver and isolated publication step without network access."""
from functools import partial
import importlib.util
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("nami_release", ROOT / "scripts/nami_release.py")
RELEASE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(RELEASE)

# Exact bytes from https://namios.dev/releases/0.51.0/{SHA256SUMS,SHA256SUMS.sig}.
CHECKSUMS = b"""543c513edf26edf267b03dbcd3fcd402c67f7a88ea383bf7f7dece4b5e48dfb5  nami-0.51.0-aarch64-darwin.tar.gz
5991fb94db234b4cefd61c716cacbb10f0aa4894a806f97235e5c690b93c4a30  nami-0.51.0-aarch64-linux.tar.gz
ff8f2a1074fc42597cf34845090324e5ae1ae3197abe0e9ddc919cb75001ae22  nami-0.51.0-x86_64-darwin.tar.gz
4aa032d790a8b1202c32c9350688e254810a2f9859d364112a694e0277f288d1  nami-0.51.0-x86_64-linux.tar.gz
c3270dd7788001b096e2524be393b09c4e6ee0c2d458fa652aa40b7a3a22d802  nami-gui-0.51.0-aarch64-linux.tar.gz
0132d75ff570aacca9aec97eb826df19d474c4c11c33388143bee56871f43af6  nami-gui-0.51.0-x86_64-linux.tar.gz
a077d55b3c49301913322279384d5523f1a4b7fbf1b9c44ad3862b8fe0669562  namios-0.51.0-x86_64.iso
a16f3f4ade01ff8679cf2ea2b57f7792cbeb1659fd2be696e44e3c8a1cc84a70  namios-image-viewer-51.0-aarch64-linux.tar.gz
f1fdfe62b9c9a975377b51794c9fc00e8fed891d5aeec48afd28a64307149411  namios-image-viewer-51.0-x86_64-linux.tar.gz
b8032b93455faec6207133c5defd8febbb97526903a5d084a1cbc38294427fb8  namios-ocr-5.5.6-aarch64-linux.tar.gz
480c06cc4a37a8ed1cecfe985006a11752574fe745cff1a6e25015ec8fb77954  namios-ocr-5.5.6-x86_64-linux.tar.gz
eecd6e3b32f2b93c936b8bcac4bbe4f21b469521511b340b1663c15212f360c1  tray-0.51.0-x86_64-linux.tar.gz
d91e98db5ce65b317e6c3fb79c4596f4312a2b1870a94ee11db7ff756ca6c749  notes.md
"""
SIGNATURE = b"""tray-3:tFYrBB3MQMKjFrX68ryiI3Zuhy2MDjeuixJRuroeq4PXh2zqGwNksLga6SYLqbEKVpH/Jr37Xty6cMjy+l76DQ==
"""
OLD = "sha256-fIHzfTYNayXw4vAQ1P87TK5HKV5f7rP22W8jfPjSJB0="
NEW = "sha256-ungWv48Bz+pBQUDeXa4iI7ADYaOWF3qctBD/YfIAFa0="  # SHA-256 of b"abc"
PIN = '''{ fetchurl }:
{
  version = "0.50.0";
  src = fetchurl {
    url = "https://namios.dev/releases/${finalAttrs.version}/nami-${finalAttrs.version}-x86_64-linux.tar.gz";
    hash = "sha256-fIHzfTYNayXw4vAQ1P87TK5HKV5f7rP22W8jfPjSJB0=";
  };
}
'''


class NamiRelease(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.pin = Path(tmp.name) / "_package.nix"
        self.pin.write_text(PIN)
        self.fetch = self.enterContext(patch.object(RELEASE, "fetch"))

    def test_latest_only_accepts_stable_versions(self):
        for raw in (b"0.51.0-rc1", b"latest", b"v0.51.0", b"0.51", b"0.51.00", b"0.51.0\nchanged=true"):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                self.fetch.return_value = raw
                RELEASE.update(self.pin)
        self.assertEqual(self.pin.read_text(), PIN)

    def test_resolve_then_recreate_without_downloading_in_publish(self):
        self.fetch.return_value = b"0.51.0\n"
        with patch.object(RELEASE, "archive", return_value=b"abc") as archive:
            result = RELEASE.update(self.pin)
        archive.assert_called_once_with("0.51.0")
        self.assertEqual(result, (True, "0.51.0", NEW))
        expected = PIN.replace("0.50.0", "0.51.0").replace(OLD, NEW)
        self.assertEqual(self.pin.read_text(), expected)
        self.pin.write_text(PIN)
        self.fetch.reset_mock()
        self.assertEqual(RELEASE.update(self.pin, *result[1:]), result)
        self.fetch.assert_not_called()
        self.assertEqual(self.pin.read_text(), expected)

    def test_unchanged_pin_is_not_rewritten(self):
        self.fetch.return_value = b"0.50.0"
        with patch.object(Path, "write_text") as write:
            self.assertEqual(RELEASE.update(self.pin), (False, "0.50.0", OLD))
            self.assertEqual(RELEASE.update(self.pin, "0.50.0", OLD), (False, "0.50.0", OLD))
        self.fetch.assert_called_once_with("latest", 64)
        write.assert_not_called()

    def test_refuse_downgrades_replacements_and_invalid_outputs(self):
        for version, digest in (("0.9.0", NEW), ("0.50.0", NEW), ("0.51.0", "sha256-bad"),
                                ("0.51.0", None), (None, NEW), ("0.51.0\nother=true", NEW)):
            with self.subTest(version=version, digest=digest), self.assertRaises(ValueError):
                RELEASE.update(self.pin, version, digest)
            self.assertEqual(self.pin.read_text(), PIN)
        self.fetch.assert_not_called()

    def test_reject_unexpected_package_or_symlink(self):
        link = self.pin.with_name("link")
        link.symlink_to(self.pin)
        with self.assertRaises(ValueError):
            RELEASE.update(link, "0.51.0", NEW)
        for bad in (PIN + PIN, PIN.replace("namios.dev", "example.invalid"), PIN.replace(OLD, "missing")):
            self.pin.write_text(bad)
            with self.assertRaises(ValueError):
                RELEASE.update(self.pin, "0.51.0", NEW)
            self.assertEqual(self.pin.read_text(), bad)

    def test_unknown_signer_cannot_authorize_archive_download(self):
        self.fetch.side_effect = [CHECKSUMS, SIGNATURE.replace(b"tray-3:", b"unknown:")]
        with self.assertRaisesRegex(ValueError, "No trusted"):
            RELEASE.archive("0.51.0")
        self.assertEqual(self.fetch.call_count, 2)

    @unittest.skipUnless(shutil.which("openssl"), "Ed25519 verification needs OpenSSL")
    def test_verify_real_release_and_reject_tampered_metadata(self):
        RELEASE.verify(CHECKSUMS, SIGNATURE)
        self.fetch.side_effect = [CHECKSUMS + b"\n", SIGNATURE]
        # Keep OpenSSL's expected signature failure out of successful CI logs.
        verify = partial(subprocess.run, stderr=subprocess.PIPE)
        with patch.object(subprocess, "run", verify), self.assertRaises(subprocess.CalledProcessError):
            RELEASE.archive("0.51.0")
        self.assertEqual(self.fetch.call_count, 2)

    @unittest.skipUnless(shutil.which("openssl"), "Ed25519 verification needs OpenSSL")
    def test_signed_manifest_cannot_authorize_different_archive_or_version(self):
        self.fetch.side_effect = [CHECKSUMS, SIGNATURE, b"wrong archive"]
        with self.assertRaisesRegex(ValueError, "archive checksum mismatch"):
            RELEASE.archive("0.51.0")
        self.fetch.side_effect = [CHECKSUMS, SIGNATURE]
        with self.assertRaisesRegex(ValueError, "one signed"):
            RELEASE.archive("0.52.0")


if __name__ == "__main__":
    unittest.main()
