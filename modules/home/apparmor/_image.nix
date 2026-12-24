{ pkgs }:
let
  inherit ((import ./_feature.nix).metadata.vendorPolicy)
    kernelArgument service includeDirectory tmpfilesRule;
  # Prepare just the include directory on first boot. The ordinary tmpfiles
  # unit and the AppArmor loader can otherwise run in either order.
  dropIn = builtins.toFile "10-snap-confine.conf" ''
    [Unit]
    RequiresMountsFor=${includeDirectory}

    [Service]
    ExecStartPre=/usr/bin/systemd-tmpfiles --create --prefix=${includeDirectory} ${tmpfilesRule}
  '';
  kargs = builtins.toFile "20-foundation-apparmor.toml" ''
    kargs = [${builtins.toJSON kernelArgument}]
  '';
in
pkgs.runCommand "foundation-dakota-apparmor" { } ''
  install -Dm644 ${dropIn} "$out/usr/lib/systemd/system/${service}.d/10-snap-confine.conf"
  install -Dm644 ${kargs} "$out/usr/lib/bootc/kargs.d/20-foundation-apparmor.toml"
''
