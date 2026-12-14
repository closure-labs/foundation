{
  "id" = "home/shell";
  "metadata" = { };
  "dependencies" = [ "providers/nixpkgs-weekly" ];
  configuration = schema: import ./_home.nix;
}
