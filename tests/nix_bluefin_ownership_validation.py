"""Both Bluefin profiles defer stock CLI tools but preserve personal Nix choices."""
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ["bbrew", "ugrep", "uutils-coreutils"]


def main():
    for foundation in ("bluefin", "bluefin-dx"):
        profile = {"schema": 4, "foundation": foundation, "hardware": "generic-x86_64",
                   "roles": [], "packages": [],
                   "identity": {"username": "alice", "homeDirectory": "/home/alice"}}
        # Share one flake per stock/personal pair, with a separate home for each.
        expression = 'let f = builtins.getFlake ' + json.dumps("path:" + ROOT.as_uri().removeprefix("file:")) + ''';
          lib = f.lib.inputs.nixpkgs.lib;
          profile = builtins.fromJSON PROFILE;
          evaluate = explicit: let
            home = f.lib.mkHomeConfiguration {
              inherit profile;
              modules = lib.optional explicit ({ pkgs, foundationPackageSets, ... }: {
                home.packages = [ foundationPackageSets.nixpkgs-unstable.bbrew pkgs.ugrep pkgs.uutils-coreutils ];
              });
            };
            names = map lib.getName home.config.home.packages;
          in {
            tools = builtins.filter (name: builtins.elem name ["bbrew" "ugrep" "uutils-coreutils"]) names;
            preparation = lib.hasInfix "foundation-prepare" home.config.home.extraBuilderCommands;
            shell = lib.hasInfix "/home/linuxbrew/.linuxbrew/bin/fzf --zsh" home.config.programs.zsh.initContent;
            stateVersion = home.config.home.stateVersion;
          };
        in { stock = evaluate false; personal = evaluate true; }
        '''.replace("PROFILE", json.dumps(json.dumps(profile)))
        pair = json.loads(subprocess.check_output([
            "nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", expression,
        ], text=True))
        for name, expected in (("stock", []), ("personal", TOOLS)):
            result = pair[name]
            assert sorted(result["tools"]) == expected, (foundation, name, result)
            assert result["preparation"] and result["shell"], result
            assert result["stateVersion"] == "26.05", result
    print("Bluefin ownership: both profiles omit automatic stock CLI duplicates and retain explicit personal packages/integration", flush=True)


if __name__ == "__main__":
    main()
