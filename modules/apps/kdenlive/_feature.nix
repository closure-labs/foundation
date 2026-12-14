import ../../profiles/composition/_nix-application-feature.nix {
  name = "kdenlive";
  input = "nixpkgs";
  attribute = "kdePackages.kdenlive";
  graphical = true;
}
