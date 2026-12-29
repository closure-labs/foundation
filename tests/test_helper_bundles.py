"""Camera helpers must import only the intended regular files."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class HelperBundles(unittest.TestCase):
    def test_exact_inputs(self):
        # Exercise the actual commands with no Nixpkgs evaluation or build.
        expression = """{ checkout, temporary }: let
          root = /. + checkout;
          tmp = /. + temporary;
          pkgs = { python3 = "python"; writeShellApplication = args: args.text; };
          ipu = import (root + "/modules/hosts/camera/ipu7/_system-package.nix") { inherit pkgs; };
        in {
          camera = builtins.attrNames (builtins.getContext ipu);
          expectedCamera = builtins.path { name = "foundation-ipu7-system-source"; path = tmp + "/camera"; };
        }"""
        # Exercise paths with spaces even when the checkout and TMPDIR have none.
        with tempfile.TemporaryDirectory(prefix="helper inputs ") as temporary:
            for name, folder, files in [
                ("camera", "modules/hosts/camera/ipu7", ["_system.py", "_policy.conf"]),
            ]:
                target = Path(temporary) / name
                target.mkdir()
                for file in files:
                    shutil.copyfile(ROOT / folder / file, target / file)
            result = json.loads(subprocess.check_output([
                "nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json",
                "--argstr", "checkout", str(ROOT), "--argstr", "temporary", temporary, "--expr", expression,
            ], text=True))
        self.assertEqual(result["camera"], [result["expectedCamera"]])


if __name__ == "__main__":
    unittest.main()
