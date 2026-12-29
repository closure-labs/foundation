import ../../profiles/composition/_application.nix {
  name = "uv";
  package = {
    label = "uv";
    description = "Python package and project manager";
    order = 50;
  };
}
