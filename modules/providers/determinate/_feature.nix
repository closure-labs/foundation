{
  "id" = "providers/determinate";
  "metadata" = { };
  "dependencies" = [ ];
  configuration = schema: { inputs, ... }: {
    imports = [ inputs.determinate.homeManagerModules.default ];
  };
}
