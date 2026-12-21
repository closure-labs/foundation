import ../../profiles/composition/_nix-application-feature.nix {
  name = "xinux-software-center";
  input = "nixpkgs-desktop";
  graphical = true;
  label = "Nix Software Center";
  recipe = "foundation-xinux-software-center";
}
