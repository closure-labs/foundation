rec {
  id = "profiles/foundations/bazzite";
  metadata.foundations = {
    label = "Bazzite Desktop";
    name = "bazzite";
    order = 40;
    template = "home-bazzite";
    osFeature = "hosts/os/bazzite";
    desktop = "kde";
  };
  dependencies = [ metadata.foundations.osFeature ];
}
