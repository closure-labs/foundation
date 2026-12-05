{
  id = "hosts/os/finite";
  metadata.ownership = "Finite owns first login, the persistent Nix store, and system services";
  dependencies = [
    "hosts/os/bluefin"
    "providers/determinate"
  ];
  schemaDependencies = { };
}
