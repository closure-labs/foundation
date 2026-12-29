{
  "id" = "capabilities/devops";
  "metadata" = {
    "capability" = {
      "label" = "Development operations";
      "order" = 110;
    };
  };
  dependencies = [
    "apps/ghostty"
    "apps/deja"
    "apps/ansible"
    "apps/openbao"
    "apps/opentofu"
    "apps/packer"
    "apps/distroshelf"
  ];
  configuration = schema: import ./_home.nix;
}
