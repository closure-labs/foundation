import ../../profiles/composition/_nix-application-feature.nix {
  name = "element";
  input = "nixpkgs-unstable";
  attribute = "element-desktop";
  graphical = true;
  recipe = "foundation-element";
  package = {
    label = "Element";
    description = "Matrix messaging client";
    category = "Team chat";
    order = 160;
  };
}
