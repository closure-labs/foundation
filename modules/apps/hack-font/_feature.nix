import ../../profiles/composition/_nix-application-feature.nix {
  name = "hack-font";
  input = "nixpkgs";
  attribute = "nerd-fonts.hack";
  package = {
    label = "Hack Nerd Font";
    description = "Hack font patched with Nerd Fonts glyphs";
    order = 10;
  };
}
