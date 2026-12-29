import ../../profiles/composition/_application.nix {
  name = "1password-cli";
  attribute = "_1password-cli";
  package = {
    label = "1Password CLI";
    description = "Command-line password manager";
    order = 70;
  };
}
