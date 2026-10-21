{
  description = "projplan: generate project plans and roadmaps";

  inputs.nixpkgs.url = "github:NixOS/nixpkgs/nixos-unstable";

  outputs = { self, nixpkgs }:
    let
      systems = [ "x86_64-linux" "aarch64-linux" "x86_64-darwin" "aarch64-darwin" ];
      forAllSystems = f: nixpkgs.lib.genAttrs systems (system: f nixpkgs.legacyPackages.${system});
    in
    {
      devShells = forAllSystems (pkgs:
        let
          python = pkgs.python312;
        in
        {
          default = pkgs.mkShell {
            packages = [
              python
              pkgs.uv
              pkgs.git
            ];

            # Dependencies are installed by uv from uv.lock into .venv. Several of them ship
            # prebuilt wheels that need the C++ runtime, which nix does not put on the default
            # library path.
            LD_LIBRARY_PATH = pkgs.lib.makeLibraryPath [
              pkgs.stdenv.cc.cc.lib
              pkgs.zlib
            ];

            UV_PYTHON = "${python}/bin/python";
            # tkinter (for the GUI) is a separate package in nixpkgs; make it visible to the venv.
            PYTHONPATH = "${python.pkgs.tkinter}/${python.sitePackages}";
            UV_PYTHON_DOWNLOADS = "never";
            MPLBACKEND = "Agg";

            shellHook = ''
              uv sync --locked --quiet
              . .venv/bin/activate
              echo "projplan devshell: run 'pytest', 'ruff check .', 'mypy' (see README.md)"
            '';
          };
        });

      formatter = forAllSystems (pkgs: pkgs.nixpkgs-fmt);
    };
}
