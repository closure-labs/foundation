import ../../profiles/composition/_application.nix {
  name = "codex-cli";
  attribute = "codex";
  package = {
    label = "Codex CLI";
    description = "OpenAI command-line coding agent";
    order = 110;
  };
}
