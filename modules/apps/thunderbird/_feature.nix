import ../../profiles/composition/_nix-application-feature.nix {
  name = "thunderbird";
  input = "nixpkgs";
  attribute = "thunderbird";
  graphical = true;
}
