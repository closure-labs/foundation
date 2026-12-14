{
  "id" = "capabilities/essentials";
  "metadata" = {
    "capability" = {
      "label" = "Browser, credentials and editor";
      "order" = 10;
    };
  };
  dependencies = [
    "apps/firefox"
    "apps/neovim"
    "apps/bitwarden"
    "apps/bitwarden-cli"
  ];
}
