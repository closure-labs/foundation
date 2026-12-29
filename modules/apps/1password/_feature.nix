import ../../profiles/composition/_application.nix {
  name = "1password";
  attribute = "_1password-gui";
  graphical = true;
  package = {
    label = "1Password";
    description = "Desktop password manager";
    order = 60;
  };
}
