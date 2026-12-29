{ nix-system-graphics, nami }:
{ config, lib, pkgs, ... }:
{
  imports = [ nix-system-graphics.systemModules.default ];

  # One driver tree for all Nix-built applications, including 32-bit games.
  system-graphics.enable = lib.mkDefault true;
  system-graphics.enable32Bit = lib.mkDefault true;
  system-graphics.package = lib.mkDefault pkgs.mesa;
  system-graphics.package32 = lib.mkDefault pkgs.pkgsi686Linux.mesa;
  system-manager.linkCurrentSystem = lib.mkDefault false;
  system-manager.preActivationAssertions.foundationNami = {
    enable = true;
    script = ''
      if [ ! -f /nix/var/nix/db/db.sqlite ]; then
        echo "Foundation requires an existing Nix store."
        exit 1
      fi
      if [ -e /etc/tmpfiles.d/nami.conf ]; then
        echo "The standalone Nami installer already manages /run/opengl-driver. Resolve the conflicting host install first."
        exit 1
      fi
    '';
  };

  environment.systemPackages = [ nami ];
  systemd.services.nami-daemon = {
    description = "Nami package store for user profiles";
    wantedBy = [ "system-manager.target" ];
    wants = [ "network-online.target" ];
    after = [ "local-fs.target" "network-online.target" "nix-daemon.socket" "systemd-tmpfiles-setup.service" ];
    # Nami detects an existing Nix store using db.sqlite and nix-store.
    path = [ config.nix.package "/usr" ];
    preStart = ''
      test -f /nix/var/nix/db/db.sqlite
      # Nami writes the index before the refresh URL. Resume an interrupted
      # first download, but leave a complete catalog alone until an upgrade.
      catalog_ready() {
        for dir in /nami/state/catalog /nami /nix/var/nami/state/catalog /nix/var/nami; do
          if [ -s "$dir/index.json" ] && [ -s "$dir/index-source" ]; then
            return 0
          fi
        done
        return 1
      }
      if ! catalog_ready; then
        ${nami}/bin/nami update --from https://namios.dev/menu/nixos-unstable
      fi
    '';
    serviceConfig = {
      ExecStart = "${nami}/bin/nami daemon";
      Restart = "on-failure";
      RestartSec = "15s";
      TimeoutStartSec = "5min";
      PrivateTmp = true;
      MemoryMax = "80%";
    };
  };
}
