args@{
  config,
  inputs,
  pkgs,
  ...
}: let
  packageSets = args.foundationPackageSets or (import ../../providers/nixpkgs/_package-sets.nix {
    inherit inputs;
    system = pkgs.stdenv.hostPlatform.system;
  });
  browser = packageSets.nixpkgs-unstable;
  finiteFirefox = config.lib.foundationIpuCamera.firefox browser.firefox;
in {
  programs = {
    firefox = {
      enable = true;
      package = config.lib.nixGL.wrap finiteFirefox;
    };
  };
}
