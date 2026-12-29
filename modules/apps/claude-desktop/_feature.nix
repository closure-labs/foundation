import ../../profiles/composition/_application.nix {
  name = "claude-desktop";
  source = "nami";
  graphical = true;
  package = {
    label = "Claude Desktop";
    description = "Claude desktop client for Linux";
    order = 100;
  };
}
