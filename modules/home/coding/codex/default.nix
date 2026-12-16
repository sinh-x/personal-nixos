{
  lib,
  pkgs,
  config,
  namespace,
  ...
}:
with lib;
let
  cfg = config.${namespace}.coding.codex;
in
{
  options.${namespace}.coding.codex = {
    enable = mkEnableOption "OpenAI Codex CLI";
    package = mkPackageOption pkgs "codex" { };
  };

  config = mkIf cfg.enable {
    home.packages = [ cfg.package ];
  };
}
