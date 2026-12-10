{
  id = "capabilities/project-tools";
  metadata.capability = {
    label = "Project tools";
    order = 126;
  };
  dependencies = [ ];
  schemaDependencies."3" = [
    "apps/just"
    "apps/uv"
  ];
}
