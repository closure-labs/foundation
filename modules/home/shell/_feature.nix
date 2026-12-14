{
  "id" = "home/shell";
  "metadata" = { };
  "dependencies" = [ "providers/nixpkgs-weekly" ];
  "schemaDependencies" = { };
  configuration = schema: import ./_home.nix;
}
