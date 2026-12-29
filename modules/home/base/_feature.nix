rec {
  "id" = "home/base";
  "metadata" = {
    "commonCapabilities" = [
      "essentials"
      "desktop-tools"
    ];
    "infrastructure" = [
      "Foundation commands and transactional activation"
      "Managed Git/nh/Zsh integration"
      "Fonts and XDG paths"
      "Generic Linux integration"
      "Role flags and existing role-specific configuration"
      "Dell panel and Intel IPU camera policy"
    ];
    "graphics" = {
      "globalLibraryExports" = false;
      "offload" = "explicit-only";
      "preferredBackend" = "nix-system-graphics";
      "vulkanDefault" = true;
      "wrapper" = null;
    };
  };
  "dependencies" = [
    "profiles/catalog"
    "profiles/schema"
    "profiles/generation"
    "profiles/editing"
    "home/construction"
    "profiles/composition"
    "providers/nami"
    "home/shell"
    "home/activation"
    "home/selinux"
    "home/commands"
    "home/password-managers"
  ] ++ map (name: "capabilities/${name}") metadata.commonCapabilities;
  configuration = schema: import ./_home.nix;
}
