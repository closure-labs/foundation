{
  "id" = "hosts/identity";
  "metadata" = { };
  "dependencies" = [ "hosts/bootloader" ];
  configuration = schema: import ./_home.nix;
}
