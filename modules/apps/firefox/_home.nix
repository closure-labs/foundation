args@{
  config,
  inputs,
  lib,
  pkgs,
  foundationComposition,
  foundationHost ? null,
  ...
}: let
  packageSets = args.foundationPackageSets or (import ../../providers/nixpkgs/_package-sets.nix {
    inherit inputs;
    system = pkgs.stdenv.hostPlatform.system;
  });
  browser = packageSets.nixpkgs-unstable;
  pipewireCameraPolicies =
    # Upstream Firefox keeps the PipeWire camera backend disabled because it
    # replaces V4L2 without a reliable fallback. Restrict it to the Dell IPU7
    # hardware, whose usable libcamera source is exposed through PipeWire.
    lib.optionalAttrs
    (
      if foundationHost != null
      then foundationHost.model == "dell-xps-9350" && foundationHost.camera
      else (config.home.sessionVariables.FINITE_HARDWARE or "") == "dell-xps-9350-intel"
    )
    {
      Preferences."media.webrtc.camera.allow-pipewire" = {
        Value = true;
        Status = "locked";
      };
    };
  finiteFirefox = browser.firefox.override {
    extraPolicies = pipewireCameraPolicies;
  };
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
    home.packages = lib.optional config.foundation.firefox.enableNativeCompanion
      (import ./_companion.nix { inherit pkgs; firefox = wrappedFirefox; });
  };
}
