# Compatibility facade; implementation belongs to its feature.
args: builtins.removeAttrs (import ../../modules/profiles/composition/_resolver.nix args) ["resolveNormalized"]
