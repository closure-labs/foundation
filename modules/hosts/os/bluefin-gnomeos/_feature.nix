{
  id = "hosts/os/bluefin-gnomeos";
  metadata = {
    ownership = "Dakota provides Ghostty and just. Chairlift provisions the Dev Container CLI and developer access.";
    hostApplications = [ "devcontainer" "ghostty" "just" ];
    roleCapabilities.developer = [ "container-development" "project-tools" ];
  };
  dependencies = [ "hosts/os/gnomeos" ];
  schemaDependencies = { };
}
