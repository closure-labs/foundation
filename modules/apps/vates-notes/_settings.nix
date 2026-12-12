{ foundationComposition, ... }: {
  xdg.desktopEntries.finite-vates-notes = import ../../providers/desktop-entry/_firefox-link.nix {
    inherit foundationComposition;
    name = "Vates Notes";
    comment = "Open Vates Notes in Firefox";
    url = "https://notes.vates.tech";
  };
}
