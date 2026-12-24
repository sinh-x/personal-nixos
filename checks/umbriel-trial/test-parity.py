#!/usr/bin/env python3
"""Compare source inventory and rendered config; not live workflow acceptance."""

import json
from pathlib import Path
import re
import sys
import tomllib

config_path, manifest_path, template_path, extras_path, host_path, diagnostic_path, noctalia_path, niri_path, niri_startup_path = map(Path, sys.argv[1:])
config = tomllib.loads(config_path.read_text())
manifest = json.loads(manifest_path.read_text())
template, extras, host = (path.read_text() for path in (template_path, extras_path, host_path))
diagnostics = json.loads(diagnostic_path.read_text())
assert diagnostics["valid"] and not diagnostics["diagnostics"], diagnostics
pattern = re.compile(r'^\s*((?:(?:Mod|Ctrl|Alt|Shift)\+)+[A-Za-z0-9]+|Print|XF86[A-Za-z0-9]+)(?:\s+[^\{]*)?\s*\{', re.M)
source = pattern.findall(template) + pattern.findall(extras)
assert len(source) == len(set(source)) == 112, (len(source), len(set(source)))
records = manifest["bindings"]
drawer_chord = "Mod+Shift+E"
assert drawer_chord not in source
assert len(records) == 114
assert {entry["source"] for entry in records} == set(source) | {drawer_chord, "Mod+Ctrl+Home"}
by_target = {}
for entry in records:
    target = entry["target"]
    if target in by_target:
        assert entry["binding"] == by_target[target]["binding"], "alias has inconsistent semantics"
    by_target[target] = entry
assert len(by_target) == 112
assert config["keybinds"]["Mod+Ctrl+Home"] == {"action": "consolidate-external", "repeat": False}
assert set(config["keybinds"]) == set(by_target)
assert config["general"]["mod_key"] == "Super"
drawer = config["keybinds"][drawer_chord]
assert drawer["repeat"] is False
assert re.fullmatch(r"spawn-floating /nix/store/[^ /]+/bin/umbriel-file-drawer", drawer["action"])
assert config["keybinds"]["Alt+F1"] == {"action": "spawn noctalia msg panel-toggle launcher"}
file_manager = config["keybinds"]["Mod+E"]["action"].removeprefix("spawn ")
assert config["keybinds"]["Mod+E"] == {"action": f"spawn {file_manager}"}
assert re.fullmatch(r"/nix/store/[^ /]+/bin/luciole", file_manager)
# Store prefixes differ between manifest fixture and real installed helper.
for target, record in by_target.items():
    binding = config["keybinds"][target]
    for key in ("allow_when_locked", "cooldown_ms", "repeat", "release"):
        assert binding.get(key) == record["binding"].get(key), (target, key)
locked = {key for key, value in config["keybinds"].items() if value.get("allow_when_locked", False)}
source_locked = {line.strip().split()[0] for line in template.splitlines() if "allow-when-locked=true" in line}
assert len(locked) == 10 and locked == source_locked
for target in ("Mod+WheelUp", "Mod+WheelDown", "Mod+Shift+WheelUp", "Mod+Shift+WheelDown"):
    assert config["keybinds"][target]["cooldown_ms"] == 150
numbered_names = ("main-term", "main-browser", "main-code", "chat", "email", "ext-term", "ext-browser", "ext-code")
for index, name in enumerate(numbered_names, 1):
    target = f"Mod+{index}"
    action = "workspace-switch" if index <= 5 else "workspace-switch-existing"
    expected = {"action": f"{action} {name}", "repeat": False}
    assert config["keybinds"][target] == expected, target
    assert by_target[target]["binding"] == expected, target
    shifted = f"Mod+Shift+{index}"
    assert config["keybinds"][shifted]["action"].startswith("spawn ")
    assert config["keybinds"][shifted]["action"].endswith(f"/bin/umbriel-trial move {name}")
assert config["keybinds"]["Ctrl+Alt+Up"] == {"action": "workspace-previous"}
assert config["keybinds"]["Ctrl+Alt+Down"] == {"action": "workspace-next"}
assert config["keybinds"]["Ctrl+Alt+B"]["action"].endswith("select browser")
assert config["keybinds"]["Mod+BracketRight"]["action"].endswith("expel")
assert config["keybinds"]["Mod+Tab"]["action"].endswith("tab next")
assert config["keybinds"]["Mod+Shift+Tab"]["action"].endswith("tab previous")
assert config["keybinds"]["Mod+I"]["action"] == config["keybinds"]["Mod+Shift+I"]["action"] == "spawn noctalia msg notification-clear-active"
assert config["keybinds"]["XF86AudioPlay"]["action"] == "spawn mpc toggle"
assert config["keybinds"]["XF86AudioNext"]["action"] == "spawn mpc next"
assert config["keybinds"]["XF86AudioPrev"]["action"] == "spawn mpc prev"
assert config["keybinds"]["XF86AudioStop"]["action"] == "spawn mpc stop"
assert config["keybinds"]["Mod+Shift+Left"]["action"] == "column-move-left"
assert config["keybinds"]["Mod+Shift+Comma"]["action"] == "column-move-to-output-left"
assert config["keybinds"]["Ctrl+Alt+Shift+Down"]["action"] == "column-move-to-workspace-next"
assert config["keybinds"]["Mod+Ctrl+Period"]["action"] == "workspace-move-to-output-right"
assert len(re.findall(r'^\s*window-rule\s*\{', template + '\n' + extras + '\n' + host, re.M)) == 17
assert len(config["window_rule"]) == 16
assert len(manifest["ruleLedger"]) == 17
assert [entry["sourceRule"] for entry in manifest["ruleLedger"]] == list(range(1, 18))
assert manifest["ruleLedger"][-1]["disposition"] == "unverified-direct-xwayland-zoom-awaits-consented-metadata"
for rule in config["window_rule"]:
    assert "zoom" not in json.dumps(rule).lower(), "unevidenced Zoom rule"
    assert "logseq" not in json.dumps(rule).lower(), "removed Logseq window rule"
assert not re.search(r'match app-id="Logseq"', extras), "removed Niri Logseq window rule"
# Viber's native Wayland ID differs from its legacy Xwayland class. Both
# compositors must route either identity to chat, without matching other apps.
chat_rules = [rule for rule in config["window_rule"] if rule.get("default_workspace") == "chat"]
assert len(chat_rules) == 1
chat_rule = chat_rules[0]
niri_chat = re.search(r'window-rule\s*\{([^{}]*open-on-workspace "chat"[^{}]*)\}', extras)
assert niri_chat is not None
niri_chat_apps = re.findall(r'match app-id="([^"]+)"', niri_chat[1])
for app in ("viber", "ViberPC"):
    assert any(re.search(pattern, app) for pattern in chat_rule["match"]["app_id"]), ("Umbriel chat", app)
    assert any(re.search(pattern, app) for pattern in niri_chat_apps), ("Niri chat", app)
for app in ("not-viber", "viber-helper"):
    assert not any(re.search(pattern, app) for pattern in chat_rule["match"]["app_id"]), app
    assert not any(re.search(pattern, app) for pattern in niri_chat_apps), app
assert chat_rule["default_focused"] is False
assert chat_rule["default_maximize"] is True
assert chat_rule["default_fullscreen"] is False
expected_names = {"main-term", "main-browser", "main-code", "chat", "email", "ext-term", "ext-browser", "ext-code"}
assert len(config["workspace"]) == 8
assert {entry["name"] for entry in config["workspace"]} == expected_names
assert config["workspace"] == [dict(name=name, home_output="eDP-1", persistent=True) for name in numbered_names]
assert {name: (o["mode"], o["scale"], o["position"]) for name, o in config["output"].items()} == {
    "ASUSTek COMPUTER INC PA248QV L8LMQS149577": ("1920x1200@59.950", 1, [0, 0]),
    "MaxCom Technical Inc MEITIANHAO 0x20230808": ("2560x1600@143.992", 1, [4992, 0]),
    "MaxCom Technical Inc 0x1B1A 0x20230808": ("2560x1600@59.995", 1, [4992, 0]),
    "LG Display 0x06AA Unknown": ("3840x2400@60.000", 1.25, [1920, 0]),
}
for name, body in re.findall(r'output "([^"]+)"\s*\{([^}]+)\}', template):
    output = config["output"][name]
    assert output["mode"] == re.search(r'mode "([^"]+)"', body)[1]
    assert output["scale"] == float(re.search(r'scale ([0-9.]+)', body)[1])
    position = re.search(r'position x=(-?\d+) y=(-?\d+)', body)
    assert output["position"] == [int(position[1]), int(position[2])]
assert config["input"]["keyboard"] == {"layout": "us", "repeat_delay": 600, "repeat_rate": 25}
assert config["input"]["touchpad"]["sensitivity"] == 0.2
assert not config["input"]["touchpad"]["natural_scroll"]
assert len(config["general"]["autostart"]) == 1
assert "startup" in config["general"]["autostart"][0]
assert "noctalia" not in config["general"]["autostart"][0]
assert not set(config["environment"]) & {"XDG_CURRENT_DESKTOP", "XDG_SESSION_DESKTOP", "XDG_SESSION_TYPE"}
niri = niri_path.read_text()
assert f'Mod+E {{ spawn "{file_manager}"; }}' in niri
for daemon in ('spawn-at-startup "mako"', 'spawn-at-startup "awww-daemon"', 'spawn-at-startup "wl-paste"', 'spawn-at-startup "fcitx5"', '~/.config/niri/scripts/statusbar', 'sleep 1 && ~/.config/niri/scripts/wallpaper --default'):
    assert daemon not in niri, "duplicate unsupervised Niri shell startup"
rendered = pattern.findall(niri)
assert len(rendered) == len(source) and set(rendered) == set(source)
assert '~/.config/niri/scripts/startup_apps' in niri
niri_startup = niri_startup_path.read_text()
assert re.findall(r'^([A-Za-z0-9-]+) &$', niri_startup, re.M) == ["discord", "signal-desktop", "Telegram", "viber"]
assert "\nsleep 2\n" in niri_startup and "exec ghostty" in niri_startup
assert not re.search(r'^\s*vivaldi\b', niri_startup, re.M), "browser must not autostart"
noctalia = tomllib.loads(noctalia_path.read_text())
assert noctalia["storage"] == {"key_source": "secret-service", "key_file": ""}
assert noctalia["wallpaper"]["directory"] == "/home/sinh/Pictures/Wallpapers"
assert not noctalia["lockscreen"]["enabled"]
assert not noctalia["shell"]["polkit_agent"]
assert noctalia["shell"]["clipboard_auto_paste"] == "off"
for name in ("copy_on_close", "close_on_copy", "close_on_save"):
    assert name not in noctalia["shell"]["screenshot"]
for name in ("save_to_file", "copy_to_clipboard", "pipe_to_command"):
    assert noctalia["shell"]["screenshot"][name] is False
assert noctalia["shell"]["screenshot"]["annotate"] is True
assert noctalia["shell"]["screenshot"]["format"] == "png"
actions = noctalia["shell"]["session"]["actions"]
assert [action["label"] for action in actions] == ["Lock", "Hibernate", "Logout", "Reboot", "Shutdown"]
assert all(action["action"] not in ("suspend", "lock_and_suspend") for action in actions)
assert actions[1]["command"].endswith("/bin/umbriel-controls hibernate")
assert noctalia["shell"]["session"]["power"]["suspend"] == actions[1]["command"]
assert all(behavior["enabled"] is False for behavior in noctalia["idle"]["behavior"].values())
# NX-083: keep the one default bar, preserve its start/end lanes and show the
# requested readings as one native center group. These are rendered-TOML
# assertions, not live bar or sensor observations.
assert list(noctalia["bar"]) == ["default"]
bar = noctalia["bar"]["default"]
assert bar.get("position", "top") == "top"
assert bar["start"] == ["launcher", "wallpaper", "workspaces"]
assert bar["center"] == ["temp", "cpu", "ram", "disk", "clock"]
assert bar["end"] == [
    "media",
    "tray",
    "notifications",
    "clipboard",
    "network",
    "bluetooth",
    "volume",
    "brightness",
    "battery",
    "control-center",
    "session",
]
assert "clock" not in bar["start"] + bar["end"], "only the center clock should show the date/time"
widgets = noctalia["widget"]
for name, stat in (("temp", "cpu_temp"), ("cpu", "cpu_usage"), ("ram", "ram_pct"), ("disk", "disk_used_pct")):
    widget = widgets[name]
    assert widget["type"] == "sysmon", name
    assert widget["stat"] == stat, name
    assert widget["visualization"] == "none", name
    assert widget["show_glyph"] is True, name
    assert widget["show_value"] is True, name
    assert widget["label_show_units"] is True, name
    assert widget["peek"] is False, name
assert widgets["disk"]["path"] == "/"
assert widgets["clock"]["type"] == "clock"
clock_format = widgets["clock"]["format"]
assert clock_format == "{:%a %b %d, %Y · %H:%M:%S}", clock_format
assert "%S" in clock_format, "clock must tick every second"
assert "%Y" in clock_format and "%G" not in clock_format, "use the calendar year, not the ISO week-based year"
monitor = noctalia["system"]["monitor"]
assert float(monitor["cpu_poll_seconds"]) == 5.0
assert float(monitor["cpu_temp_activity_threshold"]) == 60.0
assert float(monitor["cpu_temp_critical_threshold"]) == 75.0
assert "cpu_temp_sensor_path" not in monitor, "no hardcoded hwmon path"
print("PASS: source/config inventory, exact deviations, 17 rule dispositions, 8 names and declared capture/power/storage safeguards; live parity unverified")
