{
  id = "capabilities/container-development";
  metadata.capability = {
    label = "Container development";
    order = 123;
  };
  dependencies = [ ];
  schemaDependencies."3" = [
    "apps/devcontainer"
    "apps/podman-compose"
  ];
}
