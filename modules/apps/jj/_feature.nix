import ../../profiles/composition/_application.nix {
  name = "jj";
  attribute = "jujutsu";
  package = {
    label = "Jujutsu";
    description = "Jujutsu version-control system (jj)";
    order = 30;
  };
}
