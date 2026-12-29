rec {
  id = "profiles/foundations/bluefin-gnomeos";
  metadata.foundations = {
    label = "Bluefin (GNOME OS)";
    name = "bluefin-gnomeos";
    order = 5;
    template = "home-bluefin-gnomeos";
    osFeature = "hosts/os/bluefin-gnomeos";
    desktop = "gnome";
  };
  dependencies = [ metadata.foundations.osFeature ];
}
