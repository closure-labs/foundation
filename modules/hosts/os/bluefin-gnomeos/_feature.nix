{
  id = "hosts/os/bluefin-gnomeos";
  metadata = {
    ownership = "Bluefin owns its bundled Ghostty and system application defaults";
    hostApplications = [ "ghostty" ];
  };
  dependencies = [ "hosts/os/gnomeos" ];
  schemaDependencies = { };
}
