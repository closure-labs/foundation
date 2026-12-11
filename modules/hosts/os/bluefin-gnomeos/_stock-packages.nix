# Nixpkgs attributes for software that Dakota delivers outside Home Manager.
# Keep binary identities explicit when the executable differs from the package.
{ applications, hostApplications }:
let
  named = names: builtins.listToAttrs (map (name: { inherit name; value = name; }) names);
  bin = command: { binary = command; };
  native = named [
    "bash" "bzip2" "curl" "distrobox" "file" "fish" "flatpak" "gawk" "git"
    "git-lfs" "gzip" "jq" "less" "nano" "openssl" "podman" "toolbox" "vim"
    "python3" "uutils-coreutils" "wget2" "xz" "zip" "zstd"
  ] // {
    bubblewrap = "bwrap";
    diffutils = "diff";
    findutils = "find";
    gnugrep = "grep";
    gnumake = "make";
    gnupg = "gpg";
    gnused = "sed";
    gnutar = "tar";
    man-db = "man";
    openssh = "ssh";
    shared-mime-info = "update-mime-database";
    xdg-utils = "xdg-open";
  };
  # /usr/share/ublue-os/homebrew/preinstall.d/system-cli.Brewfile
  brew = named [ "fzf" "glow" "htop" "rclone" "restic" "smartmontools" "starship" "tcpdump" "tmux" ]
    // { squashfsTools = "squashfs"; yubikey-manager = "ykman"; };
  # /usr/share/flatpak/preinstall.d. Use application refs only; a similarly
  # named client or a user-installed Flatpak is not an image declaration.
  flatpaks = {
    baobab = "org.gnome.baobab";
    bazaar = "io.github.kolunmi.Bazaar";
    decibels = "org.gnome.Decibels";
    deja-dup = "org.gnome.DejaDup";
    distroshelf = "com.ranfdev.DistroShelf";
    file-roller = "org.gnome.FileRoller";
    firefox = "org.mozilla.firefox";
    gnome-calculator = "org.gnome.Calculator";
    gnome-calendar = "org.gnome.Calendar";
    gnome-characters = "org.gnome.Characters";
    gnome-clocks = "org.gnome.clocks";
    gnome-connections = "org.gnome.Connections";
    gnome-contacts = "org.gnome.Contacts";
    gnome-extension-manager = "com.mattjakeman.ExtensionManager";
    gnome-firmware = "org.gnome.Firmware";
    gnome-font-viewer = "org.gnome.font-viewer";
    gnome-logs = "org.gnome.Logs";
    gnome-maps = "org.gnome.Maps";
    gnome-text-editor = "org.gnome.TextEditor";
    gnome-weather = "org.gnome.Weather";
    gradia = "be.alexandervanhee.gradia";
    ignition = "io.github.flattool.Ignition";
    loupe = "org.gnome.Loupe";
    mission-center = "io.missioncenter.MissionCenter";
    papers = "org.gnome.Papers";
    pinta = "com.github.PintaProject.Pinta";
    showtime = "org.gnome.Showtime";
    snapshot = "org.gnome.Snapshot";
    sushi = "org.gnome.NautilusPreviewer";
  };
  # Applications already mapped to their exact OS Flatpak require no binary probe.
  commands = builtins.filter (id: !(flatpaks ? ${applications.${id}.attribute})) hostApplications;
in
  builtins.mapAttrs (_: bin) native
  // builtins.mapAttrs (_: formula: { brew = formula; }) brew
  // builtins.mapAttrs (_: id: { flatpak = id; }) flatpaks
  // builtins.listToAttrs (map (id: {
    name = applications.${id}.attribute;
    # Chairlift installs this CLI into Homebrew on demand.
    value = if id == "devcontainer" then { brewCommand = "devcontainer"; } else bin applications.${id}.attribute;
  }) commands)
