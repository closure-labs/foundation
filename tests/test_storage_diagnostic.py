"""Exercise the read-only storage command across representative mount layouts."""

from contextlib import redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "modules/home/storage/_diagnose.py"
SPEC = importlib.util.spec_from_file_location("storage_diagnostic", SCRIPT)
STORAGE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(STORAGE)
GIB = 2**30


class StorageTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.home = self.base / "home directory"
        self.nix = self.base / "nix"
        self.store = self.nix / "store"
        self.home.mkdir()
        self.store.mkdir(parents=True)
        self.mounts = {
            self.home: {
                "target": str(self.home),
                "source": "/dev/mapper/root[/home]",
                "fstype": "btrfs",
                "options": "rw,relatime,subvolid=257,subvol=/home",
                "maj:min": "0:38",
            },
            self.store: {
                "target": str(self.nix),
                "source": "/dev/mapper/root[/home/nix]",
                "fstype": "btrfs",
                "options": "rw,relatime,subvolid=257,subvol=/home",
                "maj:min": "0:38",
            },
        }
        self.rootids = {self.home: "257\n", self.store: "257\n"}
        self.calls = []

    def capture(self, command, *arguments):
        self.calls.append((command, *arguments))
        if command == "findmnt":
            path = Path(arguments[arguments.index("--target") + 1])
            return json.dumps({"filesystems": [self.mounts[path]]})
        self.assertEqual(command, "btrfs")
        self.assertEqual(arguments[:2], ("inspect-internal", "rootid"))
        return self.rootids[Path(arguments[2])]

    def diagnose(self, home=None):
        stats = SimpleNamespace(f_frsize=4096, f_bsize=8192, f_blocks=2**20, f_bfree=2**19, f_bavail=2**18)
        with patch.object(STORAGE, "capture", side_effect=self.capture), patch.object(STORAGE.os, "statvfs", return_value=stats):
            return STORAGE.diagnose(home or self.home, self.store)

    def test_bind_mount_and_home_share_the_actual_btrfs_subvolume(self):
        report = self.diagnose()
        self.assertEqual(report["schema"], 1)
        self.assertEqual(report["status"], "shared-btrfs-subvolume")
        self.assertIs(report["sharedBtrfsFilesystem"], True)
        self.assertEqual(report["home"]["subvolumeId"], 257)
        self.assertEqual(report["store"]["subvolumeId"], 257)
        self.assertEqual(report["store"]["mount"]["target"], str(self.nix))
        self.assertEqual(report["store"]["mount"]["source"], "/dev/mapper/root[/home/nix]")
        self.assertEqual(report["store"]["space"], {
            "totalBytes": 4 * GIB, "usedBytes": 2 * GIB, "freeBytes": 2 * GIB, "availableBytes": GIB,
        })
        display = STORAGE.human_report(report)
        self.assertIn("retain Nix store blocks after garbage collection", display)
        self.assertIn("Shared Btrfs filesystem space 1.0 GiB available of 4.0 GiB", display)
        self.assertEqual(display.count("GiB available"), 1)
        self.assertNotIn("Enclosing mount subvolume ID", display)

    def test_nested_subvolume_is_distinct_even_with_same_mount_subvolume(self):
        self.rootids[self.store] = "312"
        report = self.diagnose()
        self.assertEqual(report["status"], "separate-btrfs-subvolumes")
        self.assertIs(report["sharedBtrfsFilesystem"], True)
        self.assertEqual(report["store"]["subvolumeId"], 312)
        self.assertEqual(report["store"]["mount"]["mountSubvolumeId"], 257)
        display = STORAGE.human_report(report)
        self.assertIn("Enclosing mount subvolume ID 257", display)
        self.assertNotIn("retain Nix store blocks", display)

    def test_distinct_mounted_filesystems_can_reuse_the_same_subvolume_id(self):
        self.mounts[self.store]["maj:min"] = "0:44"
        report = self.diagnose()
        self.assertEqual(report["status"], "separate-btrfs-filesystems")
        self.assertIs(report["sharedBtrfsFilesystem"], False)
        self.assertEqual(report["home"]["subvolumeId"], report["store"]["subvolumeId"])
        self.assertEqual(STORAGE.human_report(report).count("GiB available"), 2)

    def test_shared_capacity_uses_lower_available_space_reading(self):
        report = self.diagnose()
        report["home"]["space"]["availableBytes"] = 2 * GIB
        display = STORAGE.human_report(report)
        self.assertIn("Shared Btrfs filesystem space 1.0 GiB available", display)
        self.assertIn("Showing the lower reading", display)
        self.assertEqual(display.count("GiB available"), 1)

    def test_non_btrfs_store_reports_space_without_btrfs_subvolume_probe(self):
        self.mounts[self.store].update(fstype="ext4", options="rw,relatime", source="/dev/nvme0n1p3")
        report = self.diagnose()
        self.assertEqual(report["status"], "not-btrfs")
        self.assertIsNone(report["store"]["subvolumeId"])
        self.assertEqual(report["store"]["space"]["availableBytes"], GIB)
        self.assertNotIn(("btrfs", "inspect-internal", "rootid", str(self.store)), self.calls)

    def test_missing_store_never_reports_its_ancestor(self):
        self.store.rmdir()
        report = self.diagnose()
        self.assertEqual(report["status"], "missing-path")
        self.assertEqual(report["store"]["status"], "missing")
        self.assertEqual(report["store"]["path"], str(self.store))
        self.assertIsNone(report["store"]["mount"])
        self.assertIsNone(report["store"]["space"])
        self.assertEqual(len(self.calls), 2)

    def test_missing_superblock_identity_or_actual_subvolume_is_indeterminate(self):
        self.mounts[self.store]["maj:min"] = "0:0"
        self.assertEqual(self.diagnose()["status"], "indeterminate")
        self.mounts[self.store]["maj:min"] = "0:38"
        self.rootids[self.store] = "not a subvolume ID"
        report = self.diagnose()
        self.assertEqual(report["status"], "indeterminate")
        self.assertIs(report["sharedBtrfsFilesystem"], True)
        self.assertEqual(report["store"]["mount"]["mountSubvolumeId"], 257)
        self.assertIsNone(report["store"]["subvolumeId"])
        self.assertIn("btrfs did not report", report["store"]["errors"][0])

    def test_symlink_preserves_the_requested_and_resolved_home_paths(self):
        symlink = self.base / "link"
        symlink.symlink_to(self.home, target_is_directory=True)
        report = self.diagnose(symlink)
        self.assertEqual(report["status"], "shared-btrfs-subvolume")
        self.assertEqual(report["home"]["path"], str(symlink))
        self.assertEqual(report["home"]["resolvedPath"], str(self.home))

    def test_mount_command_failure_keeps_layout_indeterminate(self):
        with patch.object(STORAGE.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "findmnt", stderr="mount unavailable")) as run:
            report = STORAGE.diagnose(self.home, self.store)
        self.assertEqual(report["status"], "indeterminate")
        self.assertIsNone(report["home"]["mount"])
        self.assertIn("mount unavailable", report["home"]["errors"][0])
        self.assertEqual(run.call_count, 2)
        self.assertEqual(run.call_args.kwargs["timeout"], 10)

    def test_cli_emits_one_machine_readable_document(self):
        report = self.diagnose()
        output = io.StringIO()
        with patch.object(STORAGE.Path, "home", return_value=self.home), \
                patch.object(STORAGE, "diagnose", return_value=report) as diagnose, redirect_stdout(output):
            self.assertEqual(STORAGE.main(["--json"]), 0)
        diagnose.assert_called_once_with(self.home)
        self.assertEqual(json.loads(output.getvalue()), report)

    def test_redacted_cli_shares_layout_without_identifiers_or_tool_errors(self):
        report = self.diagnose()
        report["home"]["errors"].append(f"error from {self.home} on /dev/private-uuid")
        for args in (["--redact", "--json"], ["--redact"]):
            output = io.StringIO()
            with self.subTest(args=args), patch.object(STORAGE, "diagnose", return_value=report), redirect_stdout(output):
                self.assertEqual(STORAGE.main(args), 0)
                display = output.getvalue()
                for identifying in (str(self.base), "/dev/", "subvolid=", "257", "0:38", "private-uuid"):
                    self.assertNotIn(identifying, display)
                if "--json" in args:
                    redacted = json.loads(display)
                    self.assertTrue(redacted["redacted"])
                    self.assertEqual(redacted["status"], report["status"])
                    self.assertIs(redacted["sharedBtrfsFilesystem"], True)
                    self.assertEqual(redacted["home"]["space"], report["home"]["space"])
                    self.assertEqual(redacted["store"]["mount"]["filesystem"], "btrfs")
                else:
                    self.assertIn("Shared Btrfs filesystem space 1.0 GiB available", display)
                    self.assertIn("Some storage details were unavailable.", display)

    def test_redaction_hides_custom_filesystem_names(self):
        self.mounts[self.store]["fstype"] = "fuse.private-name"
        report = self.diagnose()
        self.assertEqual(report["store"]["mount"]["filesystem"], "fuse.private-name")
        self.assertEqual(STORAGE.redact_report(report)["store"]["mount"]["filesystem"], "other")
