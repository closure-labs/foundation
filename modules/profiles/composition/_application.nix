{ id, application, configurePackage ? _: package: package }: args@{ config, inputs, lib, pkgs, foundationComposition, ... }: let
  app = foundationComposition.applications.${id} or application;
  packageSets = args.foundationPackageSets or (import ../../providers/nixpkgs/_package-sets.nix {
    inherit inputs;
    system = pkgs.stdenv.hostPlatform.system;
  });
  sources = packageSets // {
    nixpkgs = pkgs;
    devenv = inputs.devenv.packages.${pkgs.stdenv.hostPlatform.system};
  };
  source =
    if app.input == "ai"
    then inputs.${app.pin}.packages.${pkgs.stdenv.hostPlatform.system}
    else sources.${app.pin or app.input};
  raw = if (app.recipe or null) == "finite-ghostty"
    then import ../../apps/ghostty/_package.nix { inherit pkgs; }
    else if (app.recipe or null) == "foundation-xinux-software-center"
    then import ../../apps/xinux-software-center/_package.nix {
      pkgs = source;
      foundationCommand = ((import ../../../lib { inherit inputs; }).mkApplications { inherit pkgs; }).foundation;
    }
    else lib.getAttrFromPath (lib.splitString "." app.attribute) source;
  licensed = if app.input == "ai" && lib.any (license: !(license.free or true))
    (lib.toList (raw.meta.license or []))
    then assert pkgs.config.allowUnfree || pkgs.config.allowUnfreePredicate raw; raw
    else raw;
  configured = if (app.recipe or null) == "zoom-gnome-media-keys" && foundationComposition.profile.host.desktop == "gnome"
    then licensed.override {targetPkgs = p: [p.gnome-settings-daemon];}
    # This upstream revision still requests libz after its Linux package set removed it.
    # https://github.com/sadjow/codex-cli-nix/pull/198
    else if (app.recipe or null) == "foundation-codex-cli" && pkgs.stdenv.hostPlatform.isLinux
      && (inputs.codex-cli-nix.rev or null) == "b5d28681bdf1f080d5da2d5186425f2ee26502c3"
    then licensed.override {
      libz = inputs.codex-cli-nix.inputs.nixpkgs.legacyPackages.${pkgs.stdenv.hostPlatform.system}.zlib;
    }
    else if (app.recipe or null) == "foundation-chatgpt-desktop"
    then import ../../apps/chatgpt-desktop/_package.nix {package = licensed;}
    else if (app.recipe or null) == "foundation-element"
    then import ../../apps/element/_package.nix { inherit pkgs; package = licensed; }
    else configurePackage config licensed;
  wrapped = if app.graphical then config.lib.nixGL.wrap configured else configured;
  package = if app.removeIconBuildFiles or false then
    import ../../providers/graphics/_without-icon-build-files.nix { inherit pkgs; package = wrapped; } else wrapped;
  index = builtins.length (builtins.filter (name: name < id) foundationComposition.applicationIds);
in {
  home.packages = lib.mkIf (app.provider == "nix" && id != "firefox") (lib.mkOrder (800 + index) [package]);
  services.flatpak.packages = lib.mkIf (app.provider == "flatpak") (lib.mkOrder (1000 + index) [app.id]);
}
