import ../../profiles/composition/_nix-application-feature.nix {
  name = "devcontainer";
  input = "nixpkgs";
  attribute = "devcontainer";
}
