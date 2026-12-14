import ../../profiles/composition/_nix-application-feature.nix {
  name = "uv";
  input = "nixpkgs";
  package = {
    label = "uv";
    description = "Python package and project manager";
    order = 50;
  };
}
