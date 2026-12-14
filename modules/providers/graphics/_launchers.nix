{ config, foundationHost, inputs, lib, pkgs, ... }:
let
  center = inputs.self.packages.${pkgs.stdenv.hostPlatform.system}.xinux-software-center;
  manifest = lib.mapAttrs (_: app: {
    inherit (app) attribute;
    package = toString app.package;
    main = app.package.meta.mainProgram or null;
    label = app.label or null;
    required = app.required or true;
  }) config.foundation.launchers;
in {
  options.foundation.launchers = lib.mkOption {
    internal = true;
    type = lib.types.attrsOf (lib.types.attrsOf lib.types.raw);
    default = {};
    description = "Installed Nix packages to check for GNOME launchers.";
  };

  # Inspect the merged profile once, after nixGL and desktop-entry priorities.
  # Nothing runs at activation or writes to the user's XDG directories.
  config.home.extraProfileCommands = lib.mkIf (foundationHost.desktop == "gnome") (lib.mkAfter ''
    ${pkgs.python3}/bin/python3 ${./_launchers.py} "$out" ${center.appstreamData} \
      ${pkgs.writeText "foundation-launchers.json" (builtins.toJSON manifest)}
  '');
}
