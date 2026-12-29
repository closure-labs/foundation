rec {
  id = "profiles/foundations/finite";
  metadata.foundations = {
    label = "Finite";
    name = "finite";
    order = 0;
    template = "home-finite";
    osFeature = "hosts/os/finite";
    desktop = "gnome";
  };
  dependencies = [ metadata.foundations.osFeature ];
}
