rec {
  "id" = "profiles/foundations/bluefin";
  "metadata" = {
    "foundations" = {
      "label" = "Bluefin Classic";
      "name" = "bluefin";
      "order" = 10;
      "template" = "home-bluefin";
      "osFeature" = "hosts/os/bluefin";
      "desktop" = "gnome";
    };
  };
  "dependencies" = [ metadata.foundations.osFeature ];
}
