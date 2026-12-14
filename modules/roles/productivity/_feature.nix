{
  id = "roles/productivity";
  metadata.role = {
    name = "productivity";
    label = "Office and mail";
    order = 20;
  };
  dependencies = [
    "capabilities/office"
    "capabilities/mail"
  ];
}
