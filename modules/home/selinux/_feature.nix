{
  id = "home/selinux";
  metadata = { };
  dependencies = [ ];
  configuration = schema: import ./_home.nix;
}
