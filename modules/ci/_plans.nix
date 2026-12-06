# Public check names are flake targets; Python consumes their generated projection.
{
  full.checks = [
    "home"
    "password-managers"
    "profile-command"
    "nixgl-wrapper"
    "desktop-icons"
    "profile-generation"
    "check-tack-pins"
    "ci-graph"
    "consumer-template"
    "xinux-software-center"
    "stylix-profiles"
  ];
  automation.checks = [
    "profile-generation"
    "check-tack-pins"
    "ci-graph"
  ];
}
