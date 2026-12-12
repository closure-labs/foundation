{ foundationComposition, ... }: {
  xdg.desktopEntries.finite-grist = import ../../providers/desktop-entry/_firefox-link.nix {
    inherit foundationComposition;
    name = "Grist";
    comment = "Open Vates Grist in Firefox";
    url = "https://grist.vates.tech";
  };
}
