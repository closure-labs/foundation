# Group existing profile choices without changing what any choice installs.
{ contract }:
let
  definitions = {
    base = {
      label = "Base";
      order = 0;
      capabilities = contract.commonCapabilities;
      desktopApplications = contract.desktopApplications or {};
    };
    office = {
      label = "Office"; order = 10;
      capabilities = [ "office" "mail" "presentations" "pdf-tools" "notes" "file-sync" "executive-links" "trainer-links" ];
    };
    media = {
      label = "Media"; order = 20;
      capabilities = [ "playback" "audio-player" "jellyfin" "recording" "video-editing" ];
    };
    creative = { label = "Creative"; order = 30; capabilities = [ "image-editing" "painting" "modeling" ]; };
    development = {
      label = "Development"; order = 40;
      capabilities = [ "development" "devops" "container-development" "project-tools" ];
      standalone = [ "herdr" "jj" "lazygit" ];
    };
    support = {
      label = "IT and support"; order = 50;
      capabilities = [ "support-tools" "remote-desktop" "storage-diagnostics" ];
      standalone = [ "lazyssh" ];
    };
    desktop = {
      label = "Desktop and browsers"; order = 60;
      capabilities = [ "camera-controls" "chromium" "desktop-comforts" "web-apps" ];
      standalone = [ "hack-font" "ungoogled-chromium" "xinux-software-center" ];
    };
    communication = {
      label = "Communication"; order = 70;
      capabilities = [ "team-chat" ];
      standalone = [ "zoom" ];
    };
    gaming = { label = "Gaming"; order = 80; capabilities = [ "casual-games" "steam" "heroic" "lutris" ]; };
    security = { label = "Security"; order = 90; standalone = [ "1password" "1password-cli" ]; };
    ai = {
      label = "AI"; order = 100;
      standalone = [ "chatgpt-desktop" "claude-code" "claude-desktop" "codex-cli" "opencode" ];
    };
  };
  concat = f: xs: builtins.concatLists (map f xs);
  unique = values: builtins.attrNames (builtins.listToAttrs (map (name: { inherit name; value = null; }) values));
  ordered = builtins.sort builtins.lessThan;
  groupIds = builtins.attrNames definitions;
  kind = id:
    let app = contract.applications.${id}; in
    if app.provider == "desktop-entry" then "launchers"
    else if app.graphical || app.provider == "flatpak" then "graphical"
    else if builtins.elem id [ "espanso" "hack-font" ] then "other"
    else "binaries";
  groups = builtins.mapAttrs (group: d:
    let
      capabilities = d.capabilities or [];
      applications = unique (
        concat (name: contract.capabilities.${name}.applications) capabilities
        ++ builtins.concatLists (builtins.attrValues (d.desktopApplications or {}))
        ++ (d.standalone or [])
      );
    in {
      inherit (d) label order;
      inherit applications capabilities;
      common = group == "base";
      optionalPackages = builtins.filter (id: builtins.hasAttr id contract.optionalPackages) applications;
    } // (if d ? desktopApplications then { inherit (d) desktopApplications; } else {})
      // builtins.listToAttrs (map (name: {
      inherit name;
      value = builtins.filter (id: kind id == name) applications;
    }) [ "graphical" "binaries" "launchers" "other" ])) definitions;
  indexFor = field: expected:
    let
      rows = concat (group: map (name: { inherit name; value = group; }) groups.${group}.${field}) groupIds;
      index = builtins.listToAttrs rows;
    in
    assert builtins.attrNames index == ordered expected && builtins.length rows == builtins.length expected
      || throw "Foundation package groups must cover every ${field} ID exactly once";
    index;
  applicationGroups = indexFor "applications" (builtins.attrNames contract.applications);
  capabilityGroups = indexFor "capabilities" (builtins.attrNames contract.capabilities);
in
builtins.deepSeq [ applicationGroups capabilityGroups ] {
  inherit groups applicationGroups capabilityGroups;
}
