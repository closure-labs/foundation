import ../../profiles/composition/_nix-application-feature.nix {
  name = "codex-cli";
  input = "ai";
  pin = "codex-cli-nix";
  attribute = "default";
  recipe = "foundation-codex-cli";
  package = {label = "Codex CLI"; description = "OpenAI command-line coding agent"; order = 110;};
}
