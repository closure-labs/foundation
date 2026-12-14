{
  id = "roles/developer";
  metadata.role = {
    name = "developer";
    label = "Developer";
    order = 10;
  };
  dependencies = [
    "capabilities/devops"
    "capabilities/development"
    "apps/lazygit"
    "apps/lazyssh"
  ];
}
