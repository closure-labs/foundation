args@{
  inputs,
  foundationComposition,
  foundationPackageSets,
  lib,
  ...
}:
let
  packages = foundationPackageSets.nixpkgs;
  resolve = name:
    let
      package = lib.attrByPath (lib.splitString "." name) null packages;
    in
    if lib.isDerivation package
    then package
    else throw "Foundation software package '${name}' is not a package in the locked stable Nixpkgs";
  # Reuse profile providers when a later role or OS also supplies a selection.
  inventory = import ../../profiles/composition/_software-inventory.nix {
    inherit (inputs.self.lib.profileDrafts) contract;
    resolved = foundationComposition;
    homeConfig = args.config or null;
  };
  flatpaks = lib.filterAttrs (_: app: app.provider == "flatpak" && builtins.elem app.id inventory.flatpak)
    foundationComposition.applications;
  provided = inventory.nix ++ inventory.host ++ builtins.attrNames flatpaks;
  wanted = name: !(inventory.stockPackages ? ${name}) && !(builtins.elem name provided);
  additions = lib.genAttrs (builtins.filter wanted (foundationComposition.profile.softwarePackages or [])) resolve;
in {
  home.packages = builtins.attrValues additions;
  foundation.launchers = lib.mapAttrs (attribute: package: {
    inherit attribute package;
    # Software Center also installs CLI tools. Require desktop metadata first.
    required = false;
  }) additions;
}
