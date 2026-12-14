import ../../profiles/composition/_nix-application-feature.nix {
  name = "obs";
  input = "nixpkgs";
  attribute = "obs-studio";
  graphical = true;
}
