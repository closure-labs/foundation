{
  id = "hosts/desktops/gnome";
  metadata = { };
  dependencies = [
    "apps/extension-manager"
    "apps/refine"
  ];
  schemaDependencies = { };
  configuration = _: import ./_home.nix;
}
