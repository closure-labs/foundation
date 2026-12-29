import ../../profiles/composition/_application.nix {
  name = "firefox";
  graphical = true;
  settings = ./_home.nix;
  package = {
    label = "Firefox";
    description = "Mozilla web browser";
    category = "Browsers";
    order = 145;
  };
}
