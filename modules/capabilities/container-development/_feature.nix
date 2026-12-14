{
  id = "capabilities/container-development";
  metadata.capability = {
    label = "Container development";
    order = 123;
  };
  dependencies = [
    "apps/devcontainer"
    "apps/podman-compose"
  ];
}
