# GO-2026-6612. Keep the stable CLI and its tests, update its vendored
# x/net with go get golang.org/x/net@v0.65.0 and go mod tidy.
pkgs:
assert pkgs.yq-go.version == "4.54.1"
  || throw "Recheck the yq-go x/net backport against the updated stable pin";
pkgs.yq-go.overrideAttrs (old: {
  # Nixpkgs 26.11 ships yq 4.54.1 with x/net 0.59.0. Retain the
  # previously patched source and vendor tree until stable includes the fix.
  version = "4.53.2";
  src = pkgs.fetchFromGitHub {
    owner = "mikefarah";
    repo = "yq";
    tag = "v4.53.2";
    hash = "sha256-So0yUblAxLgbw1/BrOp6zj9wGMTtsspjk2UQaBIBIYE=";
  };
  patches = (old.patches or [ ]) ++ [ ./_yq-x-net.patch ];
  vendorHash = "sha256-GjK+Hr6NplLbJKe/FA2qakaVI9wLH96oRhlQguaczCw=";
})
