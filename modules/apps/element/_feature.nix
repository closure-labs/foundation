import ../../profiles/composition/_application.nix {
  name = "element";
  attribute = "element-desktop";
  graphical = true;
  package = {
    label = "Element";
    description = "Matrix messaging client";
    category = "Team chat";
    order = 160;
  };
}
