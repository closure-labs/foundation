{
  "id" = "hosts/identity";
  "metadata" = { };
  "dependencies" = [ "hosts/bootloader" ];
  "schemaDependencies" = { };
  configuration = schema: import ./_home.nix;
}
