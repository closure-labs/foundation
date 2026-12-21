# GO-2026-6612. Keep the stable CLI and its tests, update its vendored
# x/net with go get golang.org/x/net@v0.65.0 and go mod tidy.
pkgs:
assert pkgs.yq-go.version == "4.53.2"
  || throw "Recheck the yq-go x/net backport against the updated stable pin";
pkgs.yq-go.overrideAttrs (old: {
  patches = (old.patches or [ ]) ++ [ ./_yq-x-net.patch ];
  vendorHash = "sha256-GjK+Hr6NplLbJKe/FA2qakaVI9wLH96oRhlQguaczCw=";
})
