#!/usr/bin/env bash
# harness: outputs=3
# harness: keyboard=none
# The watcher transfers empty named declarations before any windows open.
set -euo pipefail

printf '\n%s\n' '
[animation]
enabled = false

[output.HEADLESS-1]
position = [0, 0]
workspaces = "dynamic"

[output.HEADLESS-2]
position = [1280, 0]
workspaces = "dynamic"

[output.HEADLESS-3]
position = [2560, 0]
workspaces = "dynamic"

[[workspace]]
output = "HEADLESS-1"
name = "main-term"

[[workspace]]
output = "HEADLESS-1"
name = "ext-term"

[[workspace]]
output = "HEADLESS-1"
name = "ext-browser"

[[workspace]]
output = "HEADLESS-1"
name = "shared"

[[workspace]]
output = "HEADLESS-3"
name = "shared"
' >> "$UMBRIEL_CONFIG"

msg() { "$UMBRIEL" msg "$@" > /dev/null; }
inventory() { "$UMBRIEL" workspace-inventory --json | jq -c '.workspaces'; }
identity() { jq -er --arg name "$1" --arg output "$2" '.[] | select(.named and .name == $name and .output == $output) | .id'; }

msg config-reload
"$UMBRIEL" settle
start=$(inventory)
term=$(identity ext-term HEADLESS-1 <<< "$start")
browser=$(identity ext-browser HEADLESS-1 <<< "$start")
shared=$(identity shared HEADLESS-3 <<< "$start")

transfer_out() {
  local name
  for name in "$@"; do
    msg workspace-move-to-output HEADLESS-2 "$name" --output HEADLESS-1
  done
  msg workspace-switch main-term --output HEADLESS-1
  "$UMBRIEL" settle
  local state
  state=$(inventory)
  [[ $(identity ext-term HEADLESS-2 <<< "$state") == "$term" ]]
  [[ $(identity ext-browser HEADLESS-2 <<< "$state") == "$browser" ]]
}

expect_returned() {
  "$UMBRIEL" settle
  local state
  state=$(inventory)
  jq -e --arg term "$term" --arg browser "$browser" --arg shared "$shared" '
    def named($name): [.[] | select(.named and .name == $name)];
    def returned($name; $id): named($name) | length == 1 and
      all(.[]; .id == $id and .output == "HEADLESS-1" and .view_count == 0 and (.active | not));
    returned("ext-term"; $term) and returned("ext-browser"; $browser)
    and (named("main-term") | length == 1 and all(.[]; .active and .output == "HEADLESS-1"))
    and (named("shared") | map(.id) == (if $shared == "" then [] else [$shared] end))
  ' <<< "$state" >/dev/null || { printf '%s\n' "$state" >&2; return 1; }
  "$UMBRIEL" workspaces --json | jq -e 'map(select(.focused) | .name) == ["main-term"]' >/dev/null
}

transfer_out ext-term ext-browser shared
"$UMBRIEL" output-destroy HEADLESS-2 > /dev/null
expect_returned
"$UMBRIEL" output-create HEADLESS-2 > /dev/null
expect_returned
transfer_out ext-term ext-browser
msg output-disable HEADLESS-2
expect_returned
msg output-enable HEADLESS-2
expect_returned

# Leave the laptop as the only evacuation destination.
"$UMBRIEL" output-destroy HEADLESS-3 >/dev/null
shared=""

# A populated transfer follows normal evacuation. Check both restore with
# a live window and closing its last window before the next reconnect.
msg workspace-switch ext-term --output HEADLESS-1
foot --title=roaming-term sleep 120 >/dev/null 2>&1 &
for _ in $(seq 60); do
  window=$("$UMBRIEL" windows --json | jq -r '.[] | select(.title == "roaming-term") | .id')
  [[ -n $window ]] && break
  sleep 0.05
done
[[ -n $window ]]
expect_window() {
  "$UMBRIEL" settle
  local ws
  ws=$(inventory | identity ext-term "$1")
  "$UMBRIEL" windows --json | jq -e --arg id "$window" --arg ws "$ws" --arg output "$1" '
    any(.[]; .id == $id and .workspace == $ws and .output == $output)' >/dev/null
}

transfer_out ext-term ext-browser
expect_window HEADLESS-2
"$UMBRIEL" output-destroy HEADLESS-2 >/dev/null
expect_window HEADLESS-1
"$UMBRIEL" output-create HEADLESS-2 >/dev/null
expect_window HEADLESS-2
inventory | jq -e '[.[] | select(.named and .name == "ext-term")] | length == 1' >/dev/null

"$UMBRIEL" output-destroy HEADLESS-2 >/dev/null
expect_window HEADLESS-1
msg window-close "$window"
for _ in $(seq 60); do
  if "$UMBRIEL" windows --json | jq -e 'length == 0' >/dev/null; then break; fi
  sleep 0.05
done
"$UMBRIEL" settle
# The temporary ID may change. Require a real declaration before reattaching.
term=$(inventory | jq -er '.[] | select(.name == "ext-term" and .named and .declaration
  and (.displaced | not) and .output == "HEADLESS-1") | .id') || {
  echo "missing ext-term declaration after closing the last displaced window" >&2
  inventory >&2
  exit 1
}
msg workspace-switch main-term --output HEADLESS-1
expect_returned
"$UMBRIEL" output-create HEADLESS-2 >/dev/null
expect_returned
transfer_out ext-term ext-browser
