#!/usr/bin/env bash
# harness: outputs=2
# Run through tests/harness/check.sh with NX087_CASES=identity.
# NX087_EVIDENCE may point to an empty private directory outside the harness.
set -euo pipefail

source "$UMBRIEL_HARNESS_LIB"
[[ ${NX087_CASES:-identity} == identity ]]
[[ $UMBRIEL_SOCKET == "$UMBRIEL_RUNTIME_DIR/umbriel-wayland-0.sock" && -S $UMBRIEL_SOCKET ]]
[[ $XDG_RUNTIME_DIR == "$UMBRIEL_RUNTIME_DIR" && $WAYLAND_DISPLAY == wayland-0 ]]
umask 077
scenario=${NX087_SCENARIO:-forward}
case $scenario in
  forward|reverse|replacement|cycles|last-close|external-only) ;;
  *) exit 2 ;;
esac
dir=${NX087_EVIDENCE:-$UMBRIEL_RUNTIME_DIR}/$scenario
mkdir "$dir"

h1=HEADLESS-1
h2=HEADLESS-2
h3=HEADLESS-3
external=(ext-term ext-browser ext-code)
names=(main-term main-browser main-code chat email "${external[@]}")
printf '%s\n' "${names[@]}" | jq -Rs 'split("\n")[:-1] | sort' > "$dir/names"

msg() {
  "$UMBRIEL" msg "$@" >/dev/null
  "$UMBRIEL" settle
}

# Keep the identity oracle independent of later output placement and focus.
snapshot() {
  local label=$1
  shift
  "$UMBRIEL" settle
  "$UMBRIEL" outputs --json | jq 'map({name,enabled,focused,active_workspace})' > "$dir/outputs"
  "$UMBRIEL" workspaces --json | jq 'map(
    if has("index") and has("output") then {id,name,named,index,output,active,focused,window_count}
    else error("missing location fields") end)' > "$dir/workspaces"
  "$UMBRIEL" windows --json | jq 'map({id,workspace,output})' > "$dir/windows"
  jq -cn --arg step "$label" --slurpfile o "$dir/outputs" --slurpfile w "$dir/workspaces" \
    --slurpfile v "$dir/windows" '{step:$step,outputs:$o[0],workspaces:$w[0],windows:$v[0]}' >> "$dir/history.jsonl"

  jq -e --args 'all(.[]; .enabled) and (map(.name) | sort) == ($ARGS.positional | sort)' \
    "$@" < "$dir/outputs" >/dev/null || { echo "$label: unexpected outputs"; return 1; }
  jq -e --slurpfile names "$dir/names" --slurpfile outputs "$dir/outputs" \
    --slurpfile ids "$dir/ids" --slurpfile clients "$dir/clients" --slurpfile views "$dir/windows" '
    ($outputs[0] | map(.name)) as $online |
    (map(select(.named)) | sort_by(.name)) as $ws |
    ($ws | map(.name)) == $names[0] and
    all(.[]; .id != null and .id != "") and
    (map(.id) | unique | length) == length and
    ($ws | map({name,id})) == $ids[0] and
    all($ws[]; . as $row |
      (if $online == [] then .index == null and .output == null
       else .index != null and ($online | index($row.output)) != null end) and
      .window_count == ([$views[0][] | select(.workspace == $row.id)] | length)) and
    ($views[0] | map({id,workspace}) | sort_by(.id)) == ($clients | sort_by(.id))
  ' "$dir/workspaces" >/dev/null || { echo "$label: workspace or window identity failed"; return 1; }
}

place_external() {
  local target=$1 name
  for name in "${external[@]}"; do
    if ! jq -e --arg n "$name" --arg t "$target" 'any(.[]; .name == $n and .output == $t)' "$dir/workspaces" >/dev/null; then
      msg workspace-move-to-output "$target" "$name"
      snapshot "manual-$name" "$h1" "$target"
    fi
  done
  jq -e --arg t "$target" 'all(.[] | select(.named);
    .output == (if .name | startswith("ext-") then $t else "HEADLESS-1" end))' "$dir/workspaces" >/dev/null
}

change_output() {
  local action=$1 connector=$2
  shift 2
  "$UMBRIEL" "output-$action" "$connector" >/dev/null
  snapshot "native-$action-$connector" "$@"
  if (( $# == 0 )); then
    # Subscriptions may coalesce transitions. Wait for an actual parked event.
    for _ in {1..100}; do
      if jq -se 'any(.[]; [.data[] | select(.named and .output == null and .index == null)] | length == 8)' \
        "$dir/events.jsonl" >/dev/null; then
        return 0
      fi
      sleep 0.02
    done
    echo "missing parked workspace event"
    return 1
  fi
}

assert_selection() {
  jq -e 'any(.[]; .name == "main-term" and .focused) and
    all(.[] | select(.name == "ext-code" or .name == "ext-browser"); .active == false)' \
    "$dir/workspaces" >/dev/null || { echo "inactive workspace took selection"; return 1; }
}

# Declare with only H2 online in the external-only startup case.
online=("$h1" "$h2")
if [[ $scenario == external-only ]]; then
  "$UMBRIEL" output-destroy "$h1" >/dev/null
  "$UMBRIEL" settle
  online=("$h2")
fi
{
  printf '\n[animation]\nenabled = false\n'
  for name in "${names[@]}"; do
    printf '\n[[workspace]]\nname = "%s"\nhome_output = "HEADLESS-1"\npersistent = true\n' "$name"
  done
} >> "$UMBRIEL_CONFIG"
"$UMBRIEL" config validate -c "$UMBRIEL_CONFIG" > "$dir/validation" 2>&1
msg config-reload
"$UMBRIEL" workspaces --json | jq 'map(select(.named) | {name,id}) | sort_by(.name)' > "$dir/ids"
: > "$dir/clients"
snapshot declared "${online[@]}"
"$UMBRIEL" subscribe workspaces > "$dir/events.jsonl" &

for pair in ext-term:a ext-term:b ext-browser:c; do
  name=${pair%:*}
  title=nx087-${pair#*:}
  if [[ $pair != ext-term:b ]]; then
    msg workspace-switch "$name"
  fi
  "$UMBRIEL_UNMAP_CLIENT" "$title" 600 400 >/dev/null 2>&1 &
  client_pid=$!
  await_window "$title"
  window_by_title "$title" | jq -ce --arg n "$name" --slurpfile ids "$dir/ids" \
    'select(.workspace == ($ids[0][] | select(.name == $n).id)) | {id,workspace}' >> "$dir/clients"
  snapshot "$title" "${online[@]}"
done
if [[ $scenario == external-only ]]; then
  exit 0
fi
place_external "$h2"
msg workspace-switch ext-term
msg workspace-switch main-term
snapshot ready "$h1" "$h2"
assert_selection

case $scenario in
  forward|reverse|replacement)
    first=$h2 second=$h1
    if [[ $scenario == reverse ]]; then
      first=$h1 second=$h2
    fi
    change_output destroy "$first" "$second"
    change_output destroy "$second"
    change_output create "$second" "$second"
    if [[ $scenario == forward ]]; then
      # Observe the laptop alone beyond the reconciliation quiet interval.
      for i in {1..10}; do
        sleep 0.5
        snapshot "laptop-$i" "$h1"
      done
    fi
    if [[ $scenario == replacement ]]; then
      change_output create "$h3" "$h1" "$h3"
      place_external "$h3"
    else
      change_output create "$first" "$h1" "$h2"
    fi
    ;;
  cycles|last-close)
    if [[ $scenario == cycles ]]; then
      for i in 1 2 3; do
        change_output destroy "$h2" "$h1"
        assert_selection
        change_output create "$h2" "$h1" "$h2"
        assert_selection
        place_external "$h2"
      done
      change_output destroy "$h1" "$h2"
      change_output create "$h1" "$h1" "$h2"
    else
      change_output destroy "$h2" "$h1"
      kill "$client_pid"
      await_window_closed nx087-c
      head -n 2 "$dir/clients" > "$dir/survivors"
      mv "$dir/survivors" "$dir/clients"
      snapshot last-close "$h1"
      assert_selection
      change_output create "$h2" "$h1" "$h2"
      assert_selection
    fi
    ;;
esac

# Each independent order needs a clean compositor, including its parked state.
if [[ $scenario == forward ]]; then
  for child in reverse replacement cycles last-close external-only; do
    env -u UMBRIEL_SOCKET -u WAYLAND_DISPLAY NX087_SCENARIO="$child" \
      bash "$UMBRIEL_REPO/tests/harness/check.sh" "$UMBRIEL" workspace/nx087_resume_identity
  done
fi
