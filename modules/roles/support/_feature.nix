{
  id = "roles/support";
  metadata.role = {
    name = "support";
    label = "Support";
    order = 30;
  };
  dependencies = [
    "capabilities/devops"
    "capabilities/support-tools"
    "apps/lazyssh"
  ];
}
