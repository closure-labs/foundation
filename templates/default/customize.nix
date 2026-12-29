{
  foundationPackageSets,
  pkgs,
  ...
}: let
  weekly = foundationPackageSets.nixpkgs-weekly;
in {
  # Login shell for this account. Use a name from /etc/shells, such as
  # "bash", "zsh" or "fish". null leaves your current login shell alone.
  # Apply from a terminal so chsh can prompt for your password.
  foundation.defaultShell = null;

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
