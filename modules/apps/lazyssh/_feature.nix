import ../../profiles/composition/_application.nix {
  name = "lazyssh";
  package = {
    label = "LazySSH";
    description = "Terminal SSH connection manager";
    category = "Terminal tools";
    order = 140;
  };
}
