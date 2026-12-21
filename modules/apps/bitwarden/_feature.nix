import ../../profiles/composition/_nix-application-feature.nix {
  name = "bitwarden";
  input = "nixpkgs-desktop";
  attribute = "bitwarden-desktop";
  graphical = true;
}
