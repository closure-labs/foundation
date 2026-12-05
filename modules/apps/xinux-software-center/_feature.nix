import ../../profiles/composition/_nix-application-feature.nix {
  name = "xinux-software-center";
  input = "nixpkgs-unstable";
  attribute = "xinux-software-center";
  graphical = true;
  recipe = "foundation-xinux-software-center";
  package = {
    label = "Nix Software Center";
    description = "Browse Nixpkgs and manage desktop applications through Foundation";
    category = "System";
    order = 160;
  };
}
