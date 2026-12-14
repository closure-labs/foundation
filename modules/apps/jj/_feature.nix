import ../../profiles/composition/_nix-application-feature.nix {
  name = "jj";
  input = "nixpkgs";
  attribute = "jujutsu";
  package = {
    label = "Jujutsu";
    description = "Jujutsu version-control system (jj)";
    order = 30;
  };
}
