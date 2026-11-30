{
  description = "Games to play: the site, its API and games.py";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = {nixpkgs, ...}: let
    systems = ["x86_64-linux" "aarch64-linux" "aarch64-darwin" "x86_64-darwin"];
    forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
  in {
    # Runs scripts/serve.py on $PORT, with the data in $GAMES_DATA or
    # ~/.local/share/tailnet-sites/games.
    packages = forAllSystems (pkgs: {
      default = pkgs.stdenvNoCC.mkDerivation {
        pname = "indie-games-2026";
        version = "0";
        src = ./.;
        nativeBuildInputs = [pkgs.makeWrapper];
        installPhase = ''
          share=$out/share/indie-games-2026
          mkdir -p $share/data
          cp -r scripts site $share/
          cp data/inspiration.json $share/data/
          makeWrapper ${pkgs.python3}/bin/python3 $out/bin/indie-games-2026 \
            --add-flags $share/scripts/serve.py --set PYTHONDONTWRITEBYTECODE 1
        '';
        meta.mainProgram = "indie-games-2026";
      };
    });
  };
}
