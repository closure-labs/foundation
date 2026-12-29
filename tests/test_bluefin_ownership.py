"""The Bluefin aspect configures stock tools without installing duplicate copies."""
import json
from pathlib import Path
import subprocess
import unittest

ROOT = Path(__file__).resolve().parents[1]


class BluefinOwnershipTests(unittest.TestCase):
    def test_aspect_adds_no_cli_packages_and_keeps_integration(self):
        expression = '''let
          args = fzf: {
            config.programs = { inherit fzf; };
            inputs = {};
            foundationPackageSets.nixpkgs-unstable.bbrew = "bbrew";
            pkgs = {
              bbrew = "bbrew"; ugrep = "ugrep"; uutils-coreutils = "uutils-coreutils";
              python3 = "python3";
              runCommand = _: _: _: "/preparation-source";
              writeShellApplication = _: "/preparation";
            };
            lib.mkOrder = order: content: { inherit order content; };
            lib.mkIf = condition: content: if condition then content else null;
          };
          defaultArgs = args { enable = false; enableZshIntegration = true; };
          module = import ROOT/modules/hosts/os/bluefin/_home.nix defaultArgs;
          fzfModule = ROOT/modules/home/shell/_host-fzf.nix;
          shell = a: (import fzfModule a).programs.zsh.initContent;
        in assert builtins.elem fzfModule module.imports; {
          packages = module.home.packages or [];
          shell = shell defaultArgs;
          managedShell = shell (args { enable = true; enableZshIntegration = true; });
          disabledShell = shell (args { enable = false; enableZshIntegration = false; });
          preparation = module.home.extraBuilderCommands;
        }'''.replace("ROOT", ".")
        actual = json.loads(subprocess.check_output([
            "nix-instantiate", "--store", "dummy://", "--eval", "--strict", "--json", "--expr", expression,
        ], cwd=ROOT, text=True))
        self.assertEqual(actual["packages"], [])
        self.assertEqual(actual["shell"]["order"], 910)
        self.assertIn("/home/linuxbrew/.linuxbrew/bin/fzf --zsh", actual["shell"]["content"])
        self.assertLess(actual["shell"]["content"].index("/usr/bin/fzf --zsh"),
                        actual["shell"]["content"].index("/home/linuxbrew/.linuxbrew/bin/fzf --zsh"))
        self.assertIsNone(actual["managedShell"])
        self.assertIsNone(actual["disabledShell"])
        self.assertIn('"$out/foundation-prepare"', actual["preparation"])


if __name__ == "__main__":
    unittest.main()
