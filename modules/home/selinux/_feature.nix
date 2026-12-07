{
  id = "home/selinux";
  metadata = { };
  dependencies = [ ];
  schemaDependencies = { };
  configuration = schema: import ./_home.nix;
}
