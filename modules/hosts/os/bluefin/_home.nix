{
  config,
  lib,
  pkgs,
  foundationHost ? { },
  ...
}:
let
  gnome = (foundationHost.desktop or "gnome") == "gnome";
  ozone = config.home.sessionVariables.NIXOS_OZONE_WL or null;
  source = pkgs.runCommand "foundation-bluefin-preparation-source" { } ''
    mkdir -p "$out"
    cp ${./_prepare.py} "$out/prepare.py"
    cp ${../../../../scripts/foundation_observations.py} "$out/foundation_observations.py"
  '';
  prepare = pkgs.writeShellApplication {
    name = "foundation-prepare";
    runtimeInputs = [ pkgs.python3 ];
    text = ''exec python3 ${source}/prepare.py "$@"'';
  };
in
{
  imports = [ ../../../home/shell/_host-fzf.nix ];

  # The pinned Firefox wrapper already supplies its native Wayland default.
  # Some pinned Chromium and Electron wrappers still use this Ozone setting.
  home.sessionVariables.NIXOS_OZONE_WL = lib.mkIf gnome (lib.mkDefault "1");
  systemd.user.sessionVariables.NIXOS_OZONE_WL = lib.mkIf (gnome && ozone != null)
    (lib.mkDefault (toString ozone));

  # Optional Bluefin CLI bundles remain user opt-ins, including bbrew/ugrep/uutils.
  # Do not add second Nix copies here or filter explicit personal packages.
  # Pinned Home Manager 24f2190 exposes this generation builder extension.
  # The generic initializer executes this fixed generation-relative entry only.
  home.extraBuilderCommands = ''
    ln -s ${prepare}/bin/foundation-prepare "$out/foundation-prepare"
  '';
}
