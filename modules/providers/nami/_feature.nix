{
  id = "providers/nami";
  metadata = {};
  dependencies = [ "providers/graphics" ];
  configuration = _: import ./_home.nix;
}
