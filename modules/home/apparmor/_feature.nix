{
  id = "home/apparmor";
  dependencies = [ ];
  # Dakota supplies the loader, parser and profiles. Image builders and the
  # Home Manager check share these expectations without importing Nixpkgs.
  metadata.vendorPolicy = {
    kernelArgument = "security=apparmor";
    service = "apparmor.service";
    requiredProfiles = [ "ping" "/usr/lib/snapd/snap-confine" ];
    includeDirectory = "/var/lib/snapd/apparmor/snap-confine";
    tmpfilesRule = "/usr/lib/tmpfiles.d/snapd.conf";
  };
  configuration = _: import ./_home.nix;
}
