{
  id = "hosts/os/bluefin-gnomeos";
  metadata = {
    ownership = "Bluefin owns its bundled Ghostty and system application defaults";
    hostApplications = [ "ghostty" ];
    roleCapabilities.developer = [ "container-development" "project-tools" ];
  };
  dependencies = [ "hosts/os/gnomeos" ];
  schemaDependencies = { };
}
