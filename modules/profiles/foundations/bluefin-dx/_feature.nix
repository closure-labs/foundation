rec {
  "id" = "profiles/foundations/bluefin-dx";
  "metadata" = {
    "foundations" = {
      "label" = "Bluefin DX";
      "name" = "bluefin-dx";
      "order" = 20;
      "template" = "home-bluefin-dx";
      "osFeature" = "hosts/os/bluefin";
      "desktop" = "gnome";
    };
  };
  "dependencies" = [ metadata.foundations.osFeature ];
}
