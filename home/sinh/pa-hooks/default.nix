# PAP-482: Drgnfly release policy. Keep the installer out of the public PA CLI.
{ inputs, pkgs, ... }:
let
  pa = inputs.pa-platform;
  share = "${pkgs.pa-platform}/share/pa-platform";
  location = {
    schema = "pa-hook-location/v1";
    authority = "/home/sinh/.local/state/pa-platform/hook-authority";
    purpose = "installation";
  };

  # These workstation pins are independent of the moving PA develop input.
  # The manifest covers the D02 archive, source decision, six files and imports.
  manifestHash = "f0c05214797b99f94565f8482a83ad234fc648c8c2519686170ee68bf7cf05d0";
  toolHash = "d777cc285b49739011dab5aec87e686a61799b9924d94813bbd1ab3c411f5c72";
  manifest = "${pa}/nix/pap-463/papc-d02.json";
  tool = "${pa}/scripts/release/hook-release.mjs";
  closure = import "${pa}/nix/pap-463/closure.nix" {
    inherit pkgs manifest;
    archive = inputs.pa-hook-runtime.outPath;
  };
  policy = pkgs.writeText "drgnfly-pa-hook-policy.json" (
    builtins.toJSON {
      inherit location manifestHash toolHash;
      owner = "sinh/Drgnfly/PAP-482";
      scope = "23ab979195a92591834b8c517cfb52736c20f3ee7cbfaff24ff28c6dd8b34b23";
      revision = pa.rev;
      source = pa.narHash;
      packages = "${share}/packages";
      closure = "${closure}";
      mv = "${pkgs.coreutils}/bin/mv";
      installer = builtins.hashFile "sha256" ./installer.mjs;
      transaction = builtins.hashFile "sha256" ./transaction.mjs;
    }
  );
  helper =
    assert builtins.hashFile "sha256" manifest == manifestHash;
    assert builtins.hashFile "sha256" tool == toolHash;
    pkgs.runCommand "drgnfly-pa-hook-installer" { } ''
      mkdir -p "$out/scripts/release" "$out/nix/pap-463"
      ln -s ${share}/packages "$out/packages"
      ln -s ${share}/node_modules "$out/node_modules"
      cp ${manifest} "$out/nix/pap-463/papc-d02.json"
      cp ${policy} "$out/policy.json"
      cp ${./installer.mjs} "$out/installer.mjs"
      cp ${./transaction.mjs} "$out/transaction.mjs"

      # Guard both ledger mutations inside PA's SQLite lock, not just in the
      # activation shell. The public tool and unbound upstream package are intact.
      substitute ${tool} "$out/scripts/release/hook-release.mjs" \
        --replace-fail 'delete process.env.PA_SQLITE_NATIVE_BINDING;' \
          "import { guard } from '../../transaction.mjs';" \
        --replace-fail 'change(ledger, () => {' \
          'const stamp = guard(authority, ledger); change(ledger, () => {' \
        --replace-fail 'ledger.revision++;' 'ledger.revision++; stamp();'
    '';
  install = pkgs.writeShellScript "drgnfly-pa-hooks" ''
    set -eu
    test "$(${pkgs.coreutils}/bin/id -un)" = sinh
    test "$HOME" = /home/sinh
    umask 077
    exec ${pkgs.util-linux}/bin/flock -n ${builtins.dirOf location.authority} \
      ${pkgs.coreutils}/bin/env -i HOME="$HOME" \
      PA_SQLITE_NATIVE_BINDING=${share}/native-addons/node-22/better_sqlite3.node \
      ${pkgs.nodejs_22}/bin/node ${helper}/installer.mjs "$@"
  '';
in
{
  # Home Manager's `run` honors dry-run. Retain the helper with this exact
  # generation for recovery without placing a release command on PATH.
  home = {
    extraBuilderCommands = ''
      ln -s ${install} "$out/pa-hooks"
    '';
    activation = {
      preparePaHooks = {
        after = [ "linkGeneration" ];
        before = [ "installPackages" ];
        data = ''
          run ${install} prepare
        '';
      };
      verifyPaHooks = {
        after = [ "installPackages" ];
        before = [ ];
        data = ''
          run ${install} verify
        '';
      };
    };
  };
}
