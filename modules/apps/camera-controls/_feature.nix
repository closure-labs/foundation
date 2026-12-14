import ../../profiles/composition/_nix-application-feature.nix {
  name = "camera-controls";
  input = "nixpkgs";
  attribute = "cameractrls-gtk4";
  graphical = true;
}
