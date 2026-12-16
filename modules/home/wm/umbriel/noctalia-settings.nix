{ controls, homeDirectory }:
let
  command = action: "${controls}/bin/umbriel-controls ${action}";
in
{
  storage = {
    key_source = "secret-service";
    key_file = "";
  };
  audio.enable_overdrive = false;
  lockscreen.enabled = false; # swaylock is the only lock client/PAM path.
  wallpaper = {
    enabled = true;
    directory = "${homeDirectory}/Pictures/Wallpapers";
  };
  # Match the source desktop's lack of automatic idle power policy. Also keep
  # the underlying suspend override guarded for explicit built-in IPC requests.
  idle = {
    behavior_order = [
      "lock"
      "screen-off"
      "lock-and-suspend"
    ];
    behavior = {
      lock.enabled = false;
      screen-off.enabled = false;
      lock-and-suspend.enabled = false;
    };
  };
  shell = {
    polkit_agent = false;
    setup_wizard_enabled = false;
    telemetry_enabled = false;
    clipboard_enabled = true;
    clipboard_auto_paste = "off";
    screenshot = {
      remember_last_region = true;
      confirm_region = true;
      annotate = true;
      skip_annotate_on_copy_save = false;
      save_to_file = false;
      copy_to_clipboard = false;
      pipe_to_command = false;
      copy_on_close = false;
      close_on_copy = false;
      close_on_save = false;
      directory = "${homeDirectory}/Pictures/Screenshots";
      format = "png";
    };
    session = {
      actions = [
        {
          action = "command";
          label = "Lock";
          command = command "lock";
        }
        {
          action = "command";
          label = "Hibernate";
          command = command "hibernate";
        }
        {
          action = "logout";
          label = "Logout";
          command = command "logout";
        }
        {
          action = "reboot";
          label = "Reboot";
          command = command "reboot";
        }
        {
          action = "shutdown";
          label = "Shutdown";
          command = command "shutdown";
        }
      ];
      power = {
        suspend = command "hibernate";
        reboot = command "reboot";
        shutdown = command "shutdown";
      };
    };
  };
  # NX-083: keep one top bar per active output and show the requested readings
  # as one native center group. Start/end stay at the pinned defaults; the CPU,
  # RAM and disk readings reuse the System panel's shared monitor rather than a
  # second poller.
  bar.default = {
    start = [
      "launcher"
      "wallpaper"
      "workspaces"
    ];
    center = [
      "temp"
      "cpu"
      "ram"
      "disk"
      "clock"
    ];
    end = [
      "media"
      "tray"
      "notifications"
      "clipboard"
      "network"
      "bluetooth"
      "volume"
      "brightness"
      "battery"
      "control-center"
      "session"
    ];
  };
  widget = {
    temp = {
      type = "sysmon";
      stat = "cpu_temp";
      visualization = "none";
      show_glyph = true;
      show_value = true;
      label_show_units = true;
      peek = false;
    };
    cpu = {
      type = "sysmon";
      stat = "cpu_usage";
      visualization = "none";
      show_glyph = true;
      show_value = true;
      label_show_units = true;
      peek = false;
    };
    ram = {
      type = "sysmon";
      stat = "ram_pct";
      visualization = "none";
      show_glyph = true;
      show_value = true;
      label_show_units = true;
      peek = false;
    };
    disk = {
      type = "sysmon";
      stat = "disk_used_pct";
      path = "/";
      visualization = "none";
      show_glyph = true;
      show_value = true;
      label_show_units = true;
      peek = false;
    };
    clock = {
      type = "clock";
      # %Y is the calendar year; %G would render the ISO week-based year.
      format = "{:%a %b %d, %Y · %H:%M:%S}";
    };
  };
  # Five-second host CPU sampling shared with the expanded System panel. The
  # tint thresholds apply only to the temperature reading (60/75 °C).
  system.monitor = {
    cpu_poll_seconds = 5;
    cpu_temp_activity_threshold = 60;
    cpu_temp_critical_threshold = 75;
  };
}
