# Ordered roots shared by home construction and the CI graph.
profile:
let
  catalog = import ../../../lib/catalog.nix;
  normalize = import ../../../lib/normalize-profile.nix { inherit catalog; };
in
import ./_selection-normalized.nix (normalize profile)
