let
  feature = import ../../profiles/composition/_nix-application-feature.nix {
    name = "chatgpt-desktop";
    input = "ai";
    pin = "chatgpt-desktop";
    attribute = "default";
    graphical = true;
    recipe = "foundation-chatgpt-desktop";
    package = {label = "ChatGPT Desktop"; description = "ChatGPT desktop client for Linux"; order = 90;};
  };
in
feature // {
  configuration = schema: {
    imports = [(feature.configuration schema) ./_home.nix];
  };
}
