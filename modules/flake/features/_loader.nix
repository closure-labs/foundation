# Pure discovery: no flake, Nixpkgs or configuration evaluation required.
{ root ? ../.. }:
let
  walk = relative: let
    directory = root + (if relative == "" then "" else "/${relative}");
    entries = builtins.readDir directory;
    here = if entries ? "_feature.nix" then [ { id = relative; path = directory + "/_feature.nix"; } ] else [];
  in here ++ builtins.concatLists (map (name:
    if entries.${name} == "directory" && builtins.substring 0 1 name != "_"
    then walk (if relative == "" then name else "${relative}/${name}") else []) (builtins.attrNames entries));
  discovered = walk "";
  features = builtins.listToAttrs (map (entry: {
    name = entry.id;
    value = let descriptor = import entry.path; in
      if descriptor.id != entry.id then throw "Feature ID must match path: ${entry.id}" else descriptor;
  }) discovered);
  current = (builtins.fromJSON (builtins.readFile ../../../lib/profile-capabilities.json)).writeSchema;
  checkSchema = schema: value:
    if schema == current then value
    else throw "Unsupported Foundation profile schema; expected schema ${toString current}. Recreate the profile with foundation home profile.";
  dependencies = schema: id: checkSchema schema features.${id}.dependencies;
  visit = trail: id:
    if !(builtins.hasAttr id features) then throw "Missing feature dependency: ${id}"
    else if builtins.elem id trail then throw "Feature dependency cycle: ${builtins.concatStringsSep " -> " (trail ++ [id])}"
    else [id] ++ builtins.concatLists (map (visit (trail ++ [id])) features.${id}.dependencies);
  unique = values: builtins.foldl' (acc: value: if builtins.elem value acc then acc else acc ++ [value]) [] values;
  closure = schema: roots: checkSchema schema (unique (builtins.concatMap (visit []) roots));
  validated = builtins.deepSeq (closure current (builtins.attrNames features)) features;
in { features = validated; inherit current dependencies closure; }
