import ../../profiles/composition/_application.nix {
  name = "claude-code";
  package = {
    label = "Claude Code";
    description = "Anthropic command-line coding agent";
    order = 120;
  };
}
