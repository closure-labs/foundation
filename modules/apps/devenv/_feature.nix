import ../../profiles/composition/_nix-application-feature.nix {
  name = "devenv";
  input = "nixpkgs-unstable";
  attribute = "devenv";
}
