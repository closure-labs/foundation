import ../../profiles/composition/_application.nix {
  name = "zoom";
  attribute = "zoom-us";
  graphical = true;
  package = {
    label = "Zoom";
    description = "Video meetings";
    order = 80;
  };
}
