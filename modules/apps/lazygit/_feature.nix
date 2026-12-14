import ../../profiles/composition/_nix-application-feature.nix {
  name = "lazygit";
  input = "nixpkgs-unstable";
  package = {
    label = "LazyGit";
    description = "Terminal user interface for Git";
    category = "Terminal tools";
    order = 130;
  };
}
