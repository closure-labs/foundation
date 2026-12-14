import ../../profiles/composition/_nix-application-feature.nix {
  name = "joplin";
  input = "nixpkgs";
  attribute = "joplin-desktop";
  graphical = true;
}
