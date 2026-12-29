rec {
  id = "profiles/foundations/silverblue";
  metadata.foundations = {
    label = "Fedora Silverblue";
    name = "silverblue";
    order = 30;
    template = "home-silverblue";
    osFeature = "hosts/os/silverblue";
    desktop = "gnome";
  };
  dependencies = [ metadata.foundations.osFeature ];
}
