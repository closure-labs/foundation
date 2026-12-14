import ../../profiles/composition/_nix-application-feature.nix {
  name = "marp";
  input = "nixpkgs";
  attribute = "marp-cli";
}
