import ../../profiles/composition/_application.nix {
  name = "espanso";
  attribute = "espanso-wayland";
  settings = ./_settings.nix;
}
