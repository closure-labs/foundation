import ../../profiles/composition/_application.nix {
  name = "chatgpt-desktop";
  attribute = "chatgpt";
  graphical = true;
  package = {
    label = "ChatGPT Desktop";
    description = "ChatGPT desktop client for Linux";
    order = 90;
  };
}
