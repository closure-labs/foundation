import ../../profiles/composition/_application.nix {
  name = "ungoogled-chromium";
  graphical = true;
  package = {
    label = "Ungoogled Chromium";
    description = "Chromium with Google service integration removed";
    category = "Browsers";
    order = 150;
  };
}
