# Drgnfly - Emberroot clone with impermanence for new 2TB SSD
# This config will be installed on the new SSD, then swapped into Emberroot hardware
{
  inputs,
  lib,
  config,
  pkgs,
  ...
}:
let
  zoomSatelliteCompat = pkgs.xwayland-satellite.overrideAttrs (old: {
    patches = (old.patches or [ ]) ++ [
      (builtins.path {
        path = ./zoom-utility-app-id.patch;
        name = "zoom-utility-app-id.patch";
      })
    ];
    patchFlags = [
      "-p1"
      "--fuzz=0"
    ];
    doCheck = true;
    nativeCheckInputs = (old.nativeCheckInputs or [ ]) ++ [ pkgs.rustfmt ];
    cargoTestFlags = (old.cargoTestFlags or [ ]) ++ [ "--lib" ];
    checkFlags = (old.checkFlags or [ ]) ++ [ "zoom_utility_identity_" ];
    preCheck = (old.preCheck or "") + ''
      rustfmt --check --edition 2024 --config skip_children=true \
        src/server/mod.rs src/server/tests.rs src/xstate/mod.rs src/xstate/tests.rs
    '';
    checkPhase = ''
      set -eo pipefail
      export CARGO_TERM_COLOR=never
      mkdir -p "$out/nix-support"
      # Keep the upstream hook's target/features and fail on its real errors.
      # A direct call preserves errexit; wait also catches log-writer failure.
      cargoCheckHook > >(tee "$out/nix-support/zoom-utility-tests.log") 2>&1
      wait "$!"
      ${pkgs.python3}/bin/python3 - "$out/nix-support/zoom-utility-tests.log" <<'PY'
      import re
      import sys
      from pathlib import Path
      text = Path(sys.argv[1]).read_text(encoding="utf-8")
      expected = {"zoom_utility_identity_" + name for name in (
          "normal_main", "formatting_utility", "other_class", "other_title",
          "missing_type", "type_precedence", "property_update_order", "remap_consistency")}
      passed = re.findall(r"^test (?:\w+::)*(zoom_utility_identity_\w+) \.\.\. ok$", text, re.M)
      assert len(passed) == 8 and set(passed) == expected
      assert re.search(r"test result: ok\. 8 passed; 0 failed; 0 ignored;", text)
      PY
    '';
  });
in
{
  # Inspectable checked output; shared package sets and other hosts stay intact.
  system.build.zoomSatelliteCompat = zoomSatelliteCompat.out;

  imports = [
    ./timelapse/drgnfly-timelapse.nix
    inputs.pa-platform.nixosModules.pa-server
    inputs.pa-platform.nixosModules.ppa-session-dashboard
    inputs.disko.nixosModules.disko
    ./disks.nix
    ./hardware-configuration.nix
    ../common/optional/pipewire.nix
    # ../common/optional/sddm.nix  # Disabled - using greetd with Umbriel
  ];

  sinh-x.default-desktop.enable = true;
  sinh-x.default-desktop.thunderbird.enable = false;

  i18n.inputMethod.fcitx5.waylandFrontend = true;

  modules = {
    r_setup.enable = false;
    python.enable = false;
    nix_ld.enable = true;
    fcitx5.enable = true;
    fcitx5.lotus.enable = true;
    fish.enable = true;
    gcloud.enable = true;
    antigravity.enable = false;
    gurk.enable = false;

    # windows manager
    wm = {
      bspwm.enable = false;
      hyprland.enable = false;
      umbriel = {
        enable = true;
        defaultSession = true; # Keep Niri selectable as a fallback.
      };
      niri = {
        enable = true;
        fileManager = pkgs.luciole;
        greetd.enable = true;
        # Password authentication lets PAM unlock the encrypted login keyring.
        greetd.autoLogin.enable = false;
      };
    };

    docker.enable = true;
    ollama.enable = true;
    thermal-printer.enable = true;

    # network
    stubby.enable = true;
    wifi.enable = true;
    wifi.interfaces = [ "wlp9s0" ];
    tailscale = {
      enable = true;
      authKeySecret = "tailscale/Drgnfly";
      hostname = "drgnfly";
      operator = "sinh";
      ssh = true;
      resumeFix = true;
      exitNode = false;
      useExitNode = true;
    };

    sops.enable = true;

    # Impermanence - tmpfs root with persistent storage
    impermanence = {
      enable = true;
      users = [ "sinh" ]; # Persist entire home directory
      tmpSize = "64G"; # 64GB /tmp tmpfs for build cache
    };
  };

  nix =
    let
      flakeInputs = lib.filterAttrs (_: lib.isType "flake") inputs;
    in
    {
      settings = {
        experimental-features = [
          "nix-command"
          "flakes"
          "ca-derivations"
        ];
        flake-registry = "";
        nix-path = config.nix.nixPath;
        trusted-users = [
          "root"
          "sinh"
        ];
        auto-optimise-store = true;
      };
      channel.enable = false;
      registry = lib.mapAttrs (_: flake: { inherit flake; }) flakeInputs;
      nixPath = lib.mapAttrsToList (n: _: "${n}=flake:${n}") flakeInputs;

      gc = {
        automatic = false;
        dates = "weekly";
        options = "--delete-older-than 28d";
      };
    };

  # Use the systemd-boot EFI boot loader.
  boot = {
    loader = {
      systemd-boot.enable = true;
      systemd-boot.configurationLimit = 5;
      efi.canTouchEfiVariables = true;
      efi.efiSysMountPoint = "/boot/efi";
    };
    # Note: deep sleep (S3) not supported on this hardware, only s2idle available
    kernelParams = [ ];
    # TigerLake 9a60 is unsupported by xe on this kernel and must use i915.
    blacklistedKernelModules = [
      "nouveau"
      "xe"
    ];
  };

  services = {
    # Personal-tool loopback ports: see docs/drgnfly-personal-tool-ports.md.
    # Both PA services reuse the home-installed PA bundle and sinh's data.
    pa-server = {
      enable = true;
      user = "sinh";
      port = 9848;
      package = pkgs.pa-platform;
    };

    ppa-session-dashboard = {
      enable = true;
      user = "sinh";
      port = 9849;
      package = pkgs.pa-platform;
    };

    ollama = {
      host = "127.0.0.1";
      port = 11434;
      openFirewall = false;
      modelsDir = "/persist/system/ollama/models";
      loadModels = [ ];
      syncModels = false;

      environmentVariables = {
        OLLAMA_NO_CLOUD = "1";
        OLLAMA_CONTEXT_LENGTH = "8192";
        OLLAMA_NUM_PARALLEL = "1";
        OLLAMA_MAX_LOADED_MODELS = "1";
        OLLAMA_DEBUG_LOG_REQUESTS = "0";
      };
    };

    # Monthly btrfs scrub to detect data corruption
    btrfs.autoScrub = {
      enable = true;
      interval = "monthly";
      fileSystems = [ "/" ];
    };

    xserver.videoDrivers = [ "nvidia" ];

    # Note: greetd is configured by modules.wm.niri when enabled
    # displayManager.autoLogin is handled by greetd.autoLogin

    printing = {
      enable = true;
      cups-pdf.enable = true;
      drivers = [ pkgs.brlaser ];
    };

    udev.packages = [ ];
  };

  services.xserver.xkb.layout = "us";
  services.libinput.enable = true;

  hardware = {
    acpilight.enable = true;
    bluetooth.enable = true;

    trackpoint = {
      enable = true;
      device = "TPPS/2 IBM TrackPoint";
      drift_time = 25;
      sensitivity = 250;
      speed = 120;
    };

    nvidia = {
      # Use the proprietary driver
      modesetting.enable = true;

      # Enable the NVIDIA settings menu
      nvidiaSettings = true;
      open = false;

      # Enable the PRIME offloading (if you have a laptop with hybrid graphics)
      prime = {
        sync.enable = false;
        offload.enable = true;
        offload.enableOffloadCmd = true; # Provides `nvidia-offload` command
        # Intel is usually the integrated GPU
        intelBusId = "PCI:0:2:0";
        # The NVIDIA GPU
        nvidiaBusId = "PCI:1:0:0";
      };

      # Optionally, enable Vulkan support if needed
      package = config.boot.kernelPackages.nvidiaPackages.stable;

      powerManagement.enable = true;
      powerManagement.finegrained = false; # Disabled - was causing suspend hangs (nvkms_unregister_backlight blocking)
      forceFullCompositionPipeline = false; # Can cause suspend issues
    };

    # Optional: Enable OpenGL
    graphics = {
      enable = true;
    };
  };

  environment.systemPackages = with pkgs; [
    # Win profile selection over the shared module's unpatched bridge on Drgnfly.
    (lib.hiPrio zoomSatelliteCompat)
    parted
    gptfdisk
    lm_sensors
    devenv
    nix-tree
    yq
    postgresql # Provides psql without enabling the PostgreSQL service
    ntfs3g
    compsize # Check btrfs compression ratios
    cargo-binstall # Install pre-built Rust binaries from GitHub (e.g., cargo binstall gurk-rs)
    uv

    usbutils # lsusb
    smartmontools # smartctl
    sdparm # SCSI/USB device parameters
    sedutil # TCG Opal SED management
    nvme-cli # NVMe drive diagnostics
    pciutils
    libva
    libva-utils # VA-API diagnostics (vainfo)
    nvidia-vaapi-driver # Native VA-API support for NVIDIA
    libvdpau-va-gl
    nvidia-system-monitor-qt
    nvtopPackages.full

  ];

  networking = {
    hostName = "Drgnfly";
    networkmanager.enable = false;
    firewall = {
      allowedTCPPorts = [ 22 ];
    };
  };

  programs.steam.enable = false;

  # QEMU/KVM virtualization for VM testing
  # Keep automatically allocated Docker bridges away from 192.168.x.x Wi-Fi gateways.
  virtualisation.docker.daemon.settings.default-address-pools = [
    {
      base = "10.240.0.0/16";
      size = 24;
    }
  ];

  virtualisation.libvirtd.enable = true;
  programs.virt-manager.enable = true;

  # libvirt 12.1.0 uses LoadCredentialEncrypted which requires systemd's
  # machine credential key — unavailable on impermanence. Clear it so libvirtd
  # manages its secrets key without systemd credential encryption.
  systemd.services.libvirtd.serviceConfig.LoadCredentialEncrypted = lib.mkForce "";

  # Add libvirtd group for this system
  users.users.sinh.extraGroups = [ "libvirtd" ];

  services = {
    upower.enable = true;
    openssh = {
      enable = true;
      settings = {
        PermitRootLogin = "no";
        PasswordAuthentication = false;
      };
    };
  };

  system.stateVersion = "24.11";
}
