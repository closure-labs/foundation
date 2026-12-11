{
  id = "hosts/os/bluefin-gnomeos";
  metadata = {
    ownership = "Dakota provides Ghostty, just and the system Flatpak defaults. Chairlift manages the Dev Container CLI.";
    # The desktop apps are declared in Dakota's /usr/share/flatpak/preinstall.d.
    hostApplications = [
      "audio-player" "devcontainer" "distroshelf" "extension-manager" "firefox"
      "ghostty" "gradia" "ignition" "just" "mission-center" "pinta"
    ];
    roleCapabilities.developer = [ "container-development" "project-tools" ];
  };
  dependencies = [ "hosts/os/gnomeos" ];
  schemaDependencies = { };
  configuration = _: import ./_home.nix;
}
