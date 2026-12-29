{
  foundationPackageSets,
  pkgs,
  ...
}: let
  weekly = foundationPackageSets.nixpkgs-weekly;
in {
  # Prefer Nami for applications. These lists merge with profile selections.
  foundation.nami = {
    nixpkgs = [ ]; # e.g. "jq"
    formula = [ ]; # Homebrew-only binaries
    flathub = [ ]; # Flathub IDs without a Nixpkgs equivalent
  };

  # For personal derivations and modules which require a store path:
  home.packages =
    (with pkgs; [
    ])
    ++ (with weekly; [
      # example
    ]);
}
