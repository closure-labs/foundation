{ config, foundationHost, lib, options, pkgs, ... }:
let
  cursor = config.home.pointerCursor;
  # Home Manager enables a declared cursor unless enable was explicitly set.
  cursorEnabled = cursor != null && (cursor.enable
    || !(builtins.any (definition: definition ? enable) options.home.pointerCursor.definitions));
  cursorEnvironment = lib.filterAttrs
    (name: value: builtins.elem name [ "XCURSOR_THEME" "XCURSOR_SIZE" ] && value != null)
    config.home.sessionVariables;
in
{
  # A user preference. The OS still controls power and lid behavior.
  dconf.settings = lib.mkIf (foundationHost.formFactor == "laptop") {
    "org/gnome/desktop/interface".show-battery-percentage = lib.mkDefault true;
  };

  # Apps started by the user manager do not source the shell's session variables.
  systemd.user.sessionVariables = lib.mkIf cursorEnabled
    (lib.mapAttrs (_: value: lib.mkDefault (toString value)) cursorEnvironment);

  # SSH and TTY shells may lack the session address even while GNOME is running.
  home.activation.foundationGnomeDconfBus = lib.mkIf
    (config.dconf.enable && (config.dconf.settings != { } || config.dconf.databases != { }))
    (lib.hm.dag.entryBetween [ "dconfSettings" ] [ "linkGeneration" ] ''
      ${builtins.readFile ./_dconf-session.sh}
      foundation_use_dconf_bus ${lib.getExe' pkgs.coreutils "timeout"} ${lib.getExe' pkgs.dbus "dbus-send"}
      unset -f foundation_use_dconf_bus
    '');

  # GNOME's portal must choose its own display backend. This also clears
  # inherited application overrides left in the user manager by older homes.
  xdg.configFile."systemd/user/xdg-desktop-portal-gnome.service.d/20-display-backend.conf".text = lib.mkDefault ''
    [Service]
    UnsetEnvironment=GDK_BACKEND
  '';
}
