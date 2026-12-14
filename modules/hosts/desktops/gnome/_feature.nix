{
  id = "hosts/desktops/gnome";
  metadata = { };
  dependencies = [
    "apps/extension-manager"
    "apps/refine"
  ];
  configuration = _: import ./_home.nix;
}
