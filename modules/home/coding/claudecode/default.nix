{
  # Snowfall Lib provides a customized `lib` instance with access to your flake's library
  # as well as the libraries available from your flake's inputs.
  lib,
  pkgs,
  inputs,
  config,
  namespace,
  ...
}:
with lib;
let
  cfg = config.${namespace}.coding.claudecode;
in
{
  options.${namespace}.coding.claudecode = {
    enable = mkEnableOption "Claude code";
  };

  config = mkIf cfg.enable {
    home.packages = [
      inputs.claude-code-nix.packages.${pkgs.stdenv.hostPlatform.system}.claude-code
    ];
  };
}
