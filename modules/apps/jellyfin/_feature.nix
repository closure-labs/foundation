import ../../profiles/composition/_nix-application-feature.nix {
  name = "jellyfin";
  input = "nixpkgs";
  attribute = "jellyfin-desktop";
  graphical = true;
}
