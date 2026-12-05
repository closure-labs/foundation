{ foundationHost, lib, ... }:
{
  # A user preference. The OS still controls power and lid behavior.
  dconf.settings = lib.mkIf (foundationHost.formFactor == "laptop") {
    "org/gnome/desktop/interface".show-battery-percentage = lib.mkDefault true;
  };

  # GNOME's portal must choose its own display backend. This also clears
  # inherited application overrides left in the user manager by older homes.
  xdg.configFile."systemd/user/xdg-desktop-portal-gnome.service.d/20-display-backend.conf".text = lib.mkDefault ''
    [Service]
    UnsetEnvironment=GDK_BACKEND
  '';
}
