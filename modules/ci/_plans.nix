# Python consumes the same check declarations through the generated graph.
let
  inherit (import ./_checks.nix) checks;
  names = map (check: check.name);
in
{
  full.checks = names checks;
  automation.checks = names (builtins.filter (check: check.automation or false) checks);
}
