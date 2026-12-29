import ../../profiles/composition/_application.nix {
  name = "hack-font";
  attribute = "nerd-fonts.hack";
  package = {
    label = "Hack Nerd Font";
    description = "Hack font patched with Nerd Fonts glyphs";
    order = 10;
  };
}
