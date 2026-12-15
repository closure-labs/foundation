{
  perSystem = { pkgs, ... }: {
    packages = {
      dakota-apparmor = import ./_image.nix { inherit pkgs; };
      dakota-apparmor-verify = pkgs.callPackage ./_verifier.nix { };
    };
  };
}
