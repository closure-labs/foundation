import ../../profiles/composition/_nix-application-feature.nix {
  name = "extension-manager";
  input = "nixpkgs";
  attribute = "gnome-extension-manager";
  graphical = true;
}
