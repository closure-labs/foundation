import ../../profiles/composition/_nix-application-feature.nix {
  name = "herdr";
  input = "nixpkgs-unstable";
  package = {
    label = "Herdr";
    description = "Terminal process manager";
    order = 20;
  };
}
