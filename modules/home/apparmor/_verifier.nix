{ coreutils, lib, writeShellApplication, fixtureRoot ? "" }:
let
  inherit ((import ./_feature.nix).metadata.vendorPolicy)
    kernelArgument service requiredProfiles;
in
writeShellApplication {
  name = "foundation-dakota-apparmor-verify";
  text = ''
    # The test derivation substitutes a fixture tree at build time.
    root=${lib.escapeShellArg fixtureRoot}
    coreutils=${coreutils}/bin
    selector=${lib.escapeShellArg kernelArgument}
    service=${lib.escapeShellArg service}
    profiles=(${lib.escapeShellArgs requiredProfiles})
  '' + builtins.readFile ./_verify.sh;
}
