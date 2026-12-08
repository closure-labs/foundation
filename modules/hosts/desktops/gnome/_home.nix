{ config, foundationHost, lib, pkgs, ... }:
{
  # A user preference. The OS still controls power and lid behavior.
  dconf.settings = lib.mkIf (foundationHost.formFactor == "laptop") {
    "org/gnome/desktop/interface".show-battery-percentage = lib.mkDefault true;
  };

  # SSH and TTY shells can have a missing or stale address while GNOME is running.
  home.activation.foundationGnomeDconfBus = lib.mkIf
    (config.dconf.enable && (config.dconf.settings != { } || config.dconf.databases != { }))
    (lib.hm.dag.entryBetween [ "dconfSettings" ] [ "linkGeneration" ] ''
      ${builtins.readFile ./_dconf-session.sh}
      foundation_use_dconf_bus ${lib.getExe' pkgs.coreutils "timeout"} ${lib.getExe' pkgs.dbus "dbus-send"}
      unset -f foundation_use_dconf_bus foundation_dconf_bus_responds
    '');

  # GNOME's portal must choose its own display backend. This also clears
  # inherited application overrides left in the user manager by older homes.
  xdg.configFile."systemd/user/xdg-desktop-portal-gnome.service.d/20-display-backend.conf".text = lib.mkDefault ''
    [Service]
    UnsetEnvironment=GDK_BACKEND
  '';
}
