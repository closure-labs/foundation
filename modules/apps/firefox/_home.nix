args@{
  config,
  inputs,
  pkgs,
  lib,
  foundationComposition,
  ...
}: let
  packageSets = args.foundationPackageSets or (import ../../providers/nixpkgs/_package-sets.nix {
    inherit inputs;
    system = pkgs.stdenv.hostPlatform.system;
  });
  browser = packageSets.nixpkgs-unstable;
  finiteFirefox = config.lib.foundationIpuCamera.firefox browser.firefox;
  wrappedFirefox = config.lib.nixGL.wrap finiteFirefox;
in {
  options.foundation.firefox.enableNativeCompanion =
    lib.mkEnableOption "the Firefox Nix launcher alongside the host browser";

  config = {
    programs.firefox = {
      enable = true;
      package = if foundationComposition.applications.firefox.provider or "nix" == "host"
        then null
        else wrappedFirefox;
    };
    foundation.launchers.firefox = lib.mkIf
      (config.programs.firefox.enable && config.programs.firefox.finalPackage != null) {
        package = config.programs.firefox.finalPackage;
        attribute = "firefox";
        label = "Firefox";
      };
    home.packages = lib.optional config.foundation.firefox.enableNativeCompanion
      (import ./_companion.nix { inherit pkgs; firefox = wrappedFirefox; });
  };
}
