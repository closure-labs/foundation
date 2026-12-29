"""Validate the typed pre-construction policy on all locked Nixpkgs channels."""
import json
import os
from pathlib import Path
import subprocess
import tempfile

from test_home import home, INFO

ROOT = Path(__file__).resolve().parents[1]
CHANNELS = ("nixpkgs", "nixpkgs-weekly", "nixpkgs-unstable", "nixpkgs-desktop")
PREFIX = 'let f = builtins.getFlake ' + json.dumps("path:" + ROOT.as_uri().removeprefix("file:")) + '; '
ALLOW_POLICIES = '''{
  default = {};
  explicit = { unfree = "allow"; };
  allowlist = { unfree = "allowlist"; allowedUnfreePackages = ["foundation-policy-fixture"]; };
}'''


def evaluate(body, check=True, environment=None):
    environment = {key: value for key, value in os.environ.items() if key != "NIXPKGS_ALLOW_UNFREE"} | (environment or {})
    return subprocess.run(["nix", "eval", "--impure", "--json", "--no-update-lock-file", "--expr", PREFIX + body],
                          check=check, text=True, capture_output=True, env=environment)


def fixture(policy, channel=None):
    expression = '''sets = import (f.outPath + "/modules/providers/nixpkgs/_package-sets.nix") {
      inputs = f.lib.inputs; system = "x86_64-linux"; packagePolicy = POLICY;
    };
    derive = pkgs: (pkgs.runCommand "foundation-policy-fixture" {
      meta.license = pkgs.lib.licenses.unfree;
    } "touch $out").drvPath;
    in '''.replace("POLICY", policy)
    return expression + (f"derive sets.{channel}" if channel else "builtins.mapAttrs (_: derive) sets")


def validate_generated_customization():
    with tempfile.TemporaryDirectory(prefix="foundation-policy-template-") as temporary:
        consumer = Path(temporary) / "consumer"
        home.make_template(ROOT, INFO, consumer)
        customization = consumer / "customize.nix"
        text = customization.read_text()
        assert text.count("# example") == 1, "Expected the public weekly package example"
        customization.write_text(text.replace("# example", '''(runCommand "foundation-policy-fixture" {
          meta.license = lib.licenses.unfree;
        } "touch $out")'''))

        def generated(policy):
            return '''generated = packagePolicy:
              let sets = import (f.outPath + "/modules/providers/nixpkgs/_package-sets.nix") {
                inputs = f.lib.inputs; system = "x86_64-linux"; inherit packagePolicy;
              };
              custom = import (builtins.toPath CUSTOMIZATION) {
                inputs = f.lib.inputs; pkgs = sets.nixpkgs; foundationPackageSets = sets;
              };
              in map (package: package.drvPath) custom.home.packages;
              in POLICY'''.replace("CUSTOMIZATION", home.nix_value(str(customization))).replace("POLICY", policy)

        allowed = json.loads(evaluate(generated(f'builtins.mapAttrs (_: generated) {ALLOW_POLICIES}')).stdout)
        assert len(allowed["default"]) == 1, allowed
        assert allowed["default"] == allowed["explicit"] == allowed["allowlist"], allowed
        for policy in ('{ unfree = "deny"; }', '{ unfree = "allowlist"; }'):
            rejected = evaluate(generated(f'generated {policy}'), check=False)
            assert rejected.returncode != 0 and "Foundation packagePolicy rejected unfree package" in rejected.stderr, rejected.stderr


def main():
    validate_generated_customization()
    defaults = json.loads(evaluate('''sets = import (f.outPath + "/modules/providers/nixpkgs/_package-sets.nix") {
      inputs = f.lib.inputs; system = "x86_64-linux";
    }; in builtins.mapAttrs (_: pkgs: pkgs.config.allowUnfree) sets''').stdout)
    assert defaults == {channel: True for channel in CHANNELS}, defaults
    # Share the flake across successful projections. Keep each refusal in its own
    # process so every channel must still produce the expected diagnostic.
    allowed = json.loads(evaluate(
        f'in builtins.mapAttrs (_: policy: let {fixture("policy")}) {ALLOW_POLICIES}'
    ).stdout)
    assert set(allowed["default"]) == set(CHANNELS), allowed
    assert allowed["default"] == allowed["explicit"] == allowed["allowlist"], allowed
    for channel in CHANNELS:
        for policy in ('{ unfree = "deny"; }', '{ unfree = "allowlist"; }',
                       '{ unfree = "allowlist"; allowedUnfreePackages = ["different-package"]; }'):
            rejected = evaluate(fixture(policy, channel), check=False)
            assert rejected.returncode != 0, (channel, policy)
            assert "Foundation packagePolicy rejected unfree package 'foundation-policy-fixture'" in rejected.stderr, rejected.stderr
    for policy in ('{ unfree = "deny"; }', '{ unfree = "allowlist"; allowedUnfreePackages = ["foundation-policy-fixture"]; }'):
        for channel in CHANNELS:
            result = evaluate(fixture(policy, channel), check=False, environment={"NIXPKGS_ALLOW_UNFREE": "1"})
            assert result.returncode != 0 and "NIXPKGS_ALLOW_UNFREE to be unset" in result.stderr, result.stderr
    homes = json.loads(evaluate('''profile = builtins.fromJSON (builtins.readFile (f.outPath + "/profile.json"));
      evaluate = packagePolicy: let
        home = f.lib.mkHomeConfiguration { inherit profile packagePolicy; };
      in {
        activation = home.activationPackage.drvPath;
        services = builtins.attrNames home.config.systemd.user.services;
        stateVersion = home.config.home.stateVersion;
      };
      in { default = evaluate {}; explicit = evaluate { unfree = "allow"; }; }
    ''').stdout)
    assert homes["default"] == homes["explicit"], homes
    assert homes["default"]["stateVersion"] == "26.05", homes
    for value in ('{ unfree = "maybe"; }', '{ unfree = false; }',
                  '{ allowedUnfreePackages = [42]; }', '{ unknown = true; }',
                  '{ unfree = "deny"; allowedUnfreePackages = ["steam"]; }',
                  '{ unfree = "allowlist"; allowedUnfreePackages = [""]; }'):
        result = evaluate('policy = import (f.outPath + "/modules/providers/nixpkgs/_policy.nix") { lib = f.lib.inputs.nixpkgs.lib; }; in policy ' + value, check=False)
        assert result.returncode != 0, value
        assert "packagePolicy" in result.stderr, result.stderr
    print("Package policy: default/explicit allow parity, deny and allowlist across all channels and generated customization; invalid policies rejected", flush=True)


if __name__ == "__main__":
    main()
