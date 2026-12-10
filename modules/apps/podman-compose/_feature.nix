import ../../profiles/composition/_nix-application-feature.nix {
  name = "podman-compose";
  input = "nixpkgs";
  attribute = "podman-compose";
}
