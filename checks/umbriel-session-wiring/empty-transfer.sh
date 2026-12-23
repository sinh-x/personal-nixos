#!/usr/bin/env bash
# harness: outputs=2
# Exercise explicit transfers and native return without a watcher.
set -euo pipefail
source "$UMBRIEL_HARNESS_LIB"
[[ $UMBRIEL_SOCKET == "$UMBRIEL_RUNTIME_DIR/umbriel-wayland-0.sock" && -S $UMBRIEL_SOCKET ]]
[[ $XDG_RUNTIME_DIR == "$UMBRIEL_RUNTIME_DIR" && $WAYLAND_DISPLAY == wayland-0 ]]
{
  printf '\n[animation]\nenabled = false\n'
  for name in main-term main-browser main-code chat email ext-term ext-browser ext-code; do
    printf '\n[[workspace]]\nname = "%s"\nhome_output = "HEADLESS-1"\npersistent = true\n' "$name"
  done
} >> "$UMBRIEL_CONFIG"

msg() { "$UMBRIEL" msg "$@" >/dev/null; }
inventory() { "$UMBRIEL" workspaces --json | jq -c 'map(select(.named)) | sort_by(.name)'; }
msg config-reload
msg workspace-switch main-term
ids=$(inventory | jq -ce 'select(length == 8) | map({id,name})')
check() {
  "$UMBRIEL" settle
  inventory | jq -e --argjson ids "$ids" --arg target "$1" --argjson count "$2" '
    map({id,name}) == $ids and
    all(.[]; .output == (if .name == "ext-term" or .name == "ext-browser"
                        then $target else "HEADLESS-1" end)) and
    all(.[] | select(.name == "ext-term" or .name == "ext-browser");
      (.output != "HEADLESS-1" or (.active | not)) and .window_count == (if .name == "ext-term" then $count else 0 end)) and
    any(.[]; .name == "main-term" and .focused and .active)' >/dev/null
  if (( $2 )); then
    "$UMBRIEL" windows --json | jq -e --arg id "$window" --argjson ids "$ids" '
      map({id,workspace}) == [{id:$id,workspace:($ids[] | select(.name=="ext-term").id)}]' >/dev/null
  fi
}

for name in ext-term ext-browser; do
  msg workspace-move-to-output HEADLESS-2 "$name"
done
msg workspace-switch main-term
check HEADLESS-2 0
for action in destroy disable; do
  if [[ $action == destroy ]]; then
    "$UMBRIEL" output-destroy HEADLESS-2 >/dev/null
    check HEADLESS-1 0
    "$UMBRIEL" output-create HEADLESS-2 >/dev/null
  else
    msg output-disable HEADLESS-2
    check HEADLESS-1 0
    msg output-enable HEADLESS-2
  fi
  check HEADLESS-2 0
done

msg workspace-switch-existing ext-term
"$UMBRIEL_UNMAP_CLIENT" roaming-term 600 400 >/dev/null 2>&1 &
client=$!
await_window roaming-term
window=$(window_by_title roaming-term | jq -er .id)
msg workspace-switch main-term
for count in 1 0; do
  "$UMBRIEL" output-destroy HEADLESS-2 >/dev/null
  check HEADLESS-1 1
  if (( ! count )); then
    kill "$client"
    await_window_closed roaming-term
    check HEADLESS-1 0
  fi
  "$UMBRIEL" output-create HEADLESS-2 >/dev/null
  check HEADLESS-2 "$count"
done
