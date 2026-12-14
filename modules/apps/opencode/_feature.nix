import ../../profiles/composition/_nix-application-feature.nix {
  name = "opencode";
  input = "nixpkgs";
  package = {
    label = "OpenCode";
    description = "Open-source coding agent";
    order = 40;
  };
}
