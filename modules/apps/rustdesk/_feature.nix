import ../../profiles/composition/_nix-application-feature.nix {
  name = "rustdesk";
  input = "nixpkgs";
  attribute = "rustdesk-flutter";
  graphical = true;
}
