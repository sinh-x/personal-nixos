{
  config,
  inputs,
  lib,
  namespace,
  pkgs,
  osConfig ? null,
  ...
}:
let
  cfg = config.${namespace}.wm.umbriel;
  primary = config.${namespace}.wm.niri.monitors.primary;
  primaryOutput = if primary == null then "eDP-1" else primary;
  adapter = pkgs.writeShellApplication {
    name = "umbriel-trial";
    runtimeInputs = [
      pkgs.rofi
      pkgs.systemd
      config.programs.noctalia.package
    ];
    text = ''
      exec ${pkgs.python3}/bin/python3 ${./ipc.py} "$@"
    '';
  };
  controls = pkgs.writeShellApplication {
    name = "umbriel-controls";
    runtimeInputs = [
      pkgs.systemd
      pkgs.swaylock
      pkgs.wireplumber
      pkgs.brightnessctl
      config.programs.noctalia.package
    ];
    text = ''
      exec ${pkgs.python3}/bin/python3 -B ${./.}/controls.py "$@"
    '';
  };
  capture = pkgs.writeShellApplication {
    name = "umbriel-capture";
    runtimeInputs = [
      pkgs.systemd
      pkgs.rofi
      pkgs.slurp
      pkgs.wf-recorder
      config.programs.noctalia.package
    ];
    text = ''
      export NX077_WF_RECORDER=${pkgs.wf-recorder}/bin/wf-recorder
      exec ${pkgs.python3}/bin/python3 -B ${./.}/capture.py "$@"
    '';
  };
  fileDrawer = pkgs.callPackage ./file-drawer.nix { };
  desktop = import ./settings.nix {
    inherit lib adapter fileDrawer;
    inherit (config.home) homeDirectory;
    fileManager = lib.getExe osConfig.modules.wm.niri.fileManager;
    primary = primaryOutput;
  };
  noctalia = pkgs.writeShellApplication {
    name = "noctalia-umbriel";
    runtimeInputs = config.programs.noctalia.extraPackages;
    text = ''
      exec ${lib.getExe config.programs.noctalia.package} "$@"
    '';
  };
in
{
  imports = [
    inputs.umbriel.homeModules.default
    inputs.noctalia.homeModules.default
  ];

  options.${namespace}.wm.umbriel.enable =
    lib.mkEnableOption "the optional Drgnfly Umbriel/Noctalia trial";

  config = lib.mkIf cfg.enable {
    assertions = [
      {
        assertion = osConfig != null && osConfig.modules.wm.umbriel.enable;
        message = "NX-077 requires the matching Drgnfly NixOS Umbriel session.";
      }
      {
        assertion = config.${namespace}.wm.niri.enable;
        message = "NX-077 must retain the Niri Home Manager configuration.";
      }
      {
        assertion = config.programs.umbriel.settings != null;
        message = "NX-077 needs its translated Umbriel configuration before activation; upstream defaults are not parity.";
      }
      {
        assertion = !config.programs.noctalia.systemd.enable;
        message = "NX-077 owns Noctalia through umbriel-session.target, not the global Home Manager target.";
      }
    ];

    programs = {
      umbriel = {
        enable = true;
        # One patched build (NX-084) shared with the NixOS session and service.
        inherit (osConfig.programs.umbriel) package;
        inherit (desktop) settings;
      };
      noctalia = {
        enable = true;
        # Do not retarget wayland.systemd.target for unrelated HM services.
        systemd.enable = false;
        settings = import ./noctalia-settings.nix {
          inherit controls;
          inherit (config.home) homeDirectory;
        };
      };
    };

    # The Niri watcher deliberately exports image AND path. It must never react
    # to an explicit Save in the trial, even when both use the same directory.
    ${namespace}.wm.niri = {
      screenshotWatcherTarget = "niri-session.target";
      isolateShellServices = true;
    };

    home.packages = [
      adapter
      controls
      capture
    ];

    systemd.user.services = {
      umbriel-workspaces = {
        Unit = {
          Description = "Umbriel named-workspace topology reconciliation";
          ConditionEnvironment = "XDG_CURRENT_DESKTOP=umbriel";
          After = [ "umbriel.service" ];
          PartOf = [ "umbriel-session.target" ];
          BindsTo = [ "umbriel.service" ];
          StartLimitIntervalSec = 120;
          StartLimitBurst = 3;
        };
        Service = {
          ExecStart = "${adapter}/bin/umbriel-trial watch --primary ${primaryOutput}";
          # Expected IPC/inventory failures stay inside the watcher. These
          # limits are for unexpected process exits only.
          Restart = "on-failure";
          RestartSec = 10;
          TimeoutStopSec = 5;
        };
        Install.WantedBy = [ "umbriel-session.target" ];
      };
      noctalia-umbriel = {
        Unit = {
          Description = "Noctalia shell for the optional Umbriel session";
          ConditionEnvironment = "XDG_CURRENT_DESKTOP=umbriel";
          After = [ "umbriel.service" ];
          Before = [ "graphical-session.target" ];
          PartOf = [ "umbriel-session.target" ];
          BindsTo = [ "umbriel.service" ];
        };
        Service = {
          Type = "notify";
          ExecStartPre = "${controls}/bin/umbriel-controls clipboard-ready";
          ExecStart = lib.getExe noctalia;
          Restart = "on-failure";
          RestartSec = 5;
          TimeoutStartSec = 30;
          TimeoutStopSec = 10;
        };
        Install.WantedBy = [ "umbriel-session.target" ];
      };

      # Niri keeps its existing compositor-owned startup. The trial starts one
      # Fcitx client from the same host package/addons, never from two autostarts.
      fcitx5-umbriel = {
        Unit = {
          Description = "Fcitx5 for Umbriel (existing host addons and Lotus server)";
          ConditionEnvironment = "XDG_CURRENT_DESKTOP=umbriel";
          After = [ "umbriel.service" ];
          PartOf = [ "umbriel-session.target" ];
          BindsTo = [ "umbriel.service" ];
        };
        Service = {
          ExecStart = "${osConfig.i18n.inputMethod.package}/bin/fcitx5";
          Restart = "on-failure";
          TimeoutStopSec = 10;
        };
        Install.WantedBy = [ "umbriel-session.target" ];
      };
    };
  };
}
