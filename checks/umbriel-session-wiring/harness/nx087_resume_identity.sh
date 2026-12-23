#!/usr/bin/env bash
# harness: outputs=2
# NX087_CASES=identity on stock or patched, native on patched, integrated with NX087_ADAPTER.
# In a separate instrumented scratch build use NX087_DEBUG=1, then also NX087_INCIDENT=1.
# NX087_EVIDENCE may point to an empty private directory outside the harness.
set -euo pipefail

source "$UMBRIEL_HARNESS_LIB"
mode=${NX087_CASES:-identity}
case $mode in identity|native|integrated) ;; *) exit 2 ;; esac
[[ $(stat -c %a "$UMBRIEL_RUNTIME_DIR") == 700 ]]
[[ $UMBRIEL_SOCKET == "$UMBRIEL_RUNTIME_DIR/umbriel-wayland-0.sock" && -S $UMBRIEL_SOCKET ]]
[[ $XDG_RUNTIME_DIR == "$UMBRIEL_RUNTIME_DIR" && $WAYLAND_DISPLAY == wayland-0 ]]
umask 077
scenario=${NX087_SCENARIO:-forward}
case $scenario in
  forward|reverse|replacement|cycles|last-close|external-only|proxy) ;;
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
  if [[ $mode == integrated ]]; then
    await_split "$target"
    return
  fi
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

# The watcher must be confined to this check's compositor and lifetime.
start_watcher() {
  [[ $NX087_ADAPTER == /* && -f $NX087_ADAPTER ]]
  [[ $UMBRIEL_RUNTIME_DIR == /tmp/umv.* && ! -L $UMBRIEL_RUNTIME_DIR ]]
  [[ -O $UMBRIEL_SOCKET && -O $UMBRIEL_RUNTIME_DIR && ! -L $UMBRIEL_SOCKET ]]
  [[ $(stat -c %a "$UMBRIEL_RUNTIME_DIR") == 700 ]]
  XDG_RUNTIME_DIR="$UMBRIEL_RUNTIME_DIR" python3 -B "$NX087_ADAPTER" watch --primary "$h1" \
    > "$dir/watcher.log" 2>&1 &
  watcher=$!
  trap 'kill "$watcher" 2>/dev/null || true; wait "$watcher" || true' EXIT
}

integrated_keys() {
  local digit recipient marker
  for digit in 6 7 8; do
    "$UMBRIEL_POINTER_CLIENT" 1 1 keyboard-only mod logo tap "$((digit+1))" mod none
    snapshot "integrated-key-$digit" "$h1" "$1"
    jq -e --arg name "${names[digit-1]}" --slurpfile outputs "$dir/outputs" '
      [.[] | select(.focused)] as $ws |
      ($ws | length) == 1 and $ws[0].name == $name and
      ([$outputs[0][] | select(.focused) | .active_workspace] == [$ws[0].id])' "$dir/workspaces" >/dev/null
    recipient=$("$UMBRIEL" windows --json | jq -r '.[] | select(.active) | .title')
    case $digit:$recipient in
      6:nx087-a|6:nx087-b|7:nx087-c|8:) ;;
      7:) [[ $scenario == last-close ]] ;;
      *) return 1 ;;
    esac
    marker=$((digit+20))
    "$UMBRIEL_POINTER_CLIENT" 1 1 keyboard-only tap "$marker"
    sleep .15
    for title in nx087-a nx087-b nx087-c; do
      if [[ $title == "$recipient" ]]; then
        grep -q "keyboard-key code=$marker state=pressed" "$dir/$title.log"
      elif grep -q "keyboard-key code=$marker state=pressed" "$dir/$title.log"; then
        return 1
      fi
    done
  done
}

await_split() {
  local target=$1
  for _ in {1..120}; do
    kill -0 "$watcher"
    if "$UMBRIEL" workspaces --json | jq -e --arg t "$target" '
      [.[] | select(.named)] | length == 8 and all(.[];
      .output == (if .name | startswith("ext-") then $t else "HEADLESS-1" end))' >/dev/null; then
      snapshot verified "$h1" "$target"
      return
    fi
    sleep .1
  done
  echo "watcher did not settle"
  return 1
}

# A separate client per request also exercises watcher exit between calls.
native_cases() {
  python3 -I -B - "$dir" <<'PY'
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

env = os.environ
out = Path(sys.argv[1])
binary = env["UMBRIEL"]
names = ["main-term", "main-browser", "main-code", "chat", "email",
         "ext-term", "ext-browser", "ext-code"]
h1, h2 = "HEADLESS-1", "HEADLESS-2"
clients = {}
debug = env.get("NX087_DEBUG") == "1"


def run(*args):
    return subprocess.check_output([binary, *args], text=True, timeout=5)


def rows(kind):
    return json.loads(run(kind, "--json"))


def record(step):
    data = {"step": step}
    for kind in ("workspaces", "outputs", "windows"):
        data[kind] = [{k: v for k, v in row.items() if k in (
            "id", "name", "output", "active", "focused", "workspace", "active_workspace",
            "floating", "minimized", "pinned", "scratchpad", "parent")} for row in rows(kind)]
    with (out / "native.jsonl").open("a") as log:
        print(json.dumps(data), file=log)


def request(op, **args):
    payload = dict(cmd="workspace-placement", version=1, op=op) | args
    with socket.socket(socket.AF_UNIX) as conn:
        conn.settimeout(3)
        conn.connect(env["UMBRIEL_SOCKET"])
        conn.sendall((json.dumps(payload) + "\n").encode())
        return json.loads(conn.makefile("rb").readline(65536))


def status():
    reply = request("status")["ok"]
    assert reply["version"] == 1 and "token" not in reply
    with (out / "status.jsonl").open("a") as log:
        print(json.dumps(reply), file=log)
    return reply


def wait(test):
    for _ in range(100):
        if test():
            return
        time.sleep(.03)
    raise AssertionError(test)


def msg(*args):
    run("msg", *args)
    run("settle")


def output(action):
    run("output-" + action, h2)
    run("settle")
    record(action)


def spawn(title, parent=None):
    log = out / (title + ".log")
    cmd = [env["UMBRIEL_SEAT_LOG_CLIENT"], title]
    options = dict(EXPORT_TOPLEVEL="1")
    if parent:
        lines = (out / (parent + ".log")).read_text().splitlines()
        handle, = [line.split("=", 1)[1] for line in lines if line.startswith("exported handle=")]
        options = dict(TRANSIENT_FOREIGN_HANDLE=handle)
        cmd = [env["UMBRIEL_UNMAP_CLIENT"], title, "300", "200"]
    with log.open("w") as stream:
        clients[title] = subprocess.Popen(cmd, env={**env, **options}, stdout=stream,
                                          stderr=subprocess.STDOUT)
    wait(lambda: any(w["title"] == title for w in rows("windows")))
    run("settle")


def key(code, mod="logo"):
    subprocess.run([env["UMBRIEL_POINTER_CLIENT"], "1", "1", "keyboard-only", "mod",
                    mod, "tap", str(code), "mod", "none"], check=True, timeout=4)
    run("settle")


def selected(name, recipient):
    ws, = [w for w in rows("workspaces") if w["focused"]]
    display, = [o for o in rows("outputs") if o["focused"]]
    assert (ws["name"], ws["output"], ws["id"]) == (name, display["name"], display["active_workspace"]), ws

    def counts():
        return {t: (out / (t + ".log")).read_text().count("keyboard-key code=30 state=pressed")
                for t in clients}

    expected = counts()
    if recipient:
        expected[recipient] += 1
    key(30, "none")
    time.sleep(.07)
    assert counts() == expected, (name, counts(), expected)
    record("typed-" + name)


def reserve(name):
    wait(lambda: status()["ready"])
    state = status()["state"]
    args = dict(state=state, name=name, destination=h2)
    res = request("reserve", **args)["ok"]
    assert "err" in request("reserve", **args)
    assert status()["pending"]
    return dict(token=res["token"], session=state["session"])


def members():
    return {v["id"]: (v["workspace"], v["floating"], v["minimized"], v["pinned"],
                      v.get("scratchpad"), v.get("parent")) for v in rows("windows")}


def home():
    key(102, "logo+ctrl")


def switches():
    for code, name, recipient in zip((7, 8, 9), names[5:], ("term", "browser", None)):
        for _ in range(2):
            key(code)
            selected(name, recipient)


for name, title in zip(("main-term", "chat", "ext-term", "ext-browser"),
                       ("main", "chat", "term", "browser")):
    msg("workspace-switch", name)
    spawn(title)
switches()
msg("workspace-switch", "main-term")
baseline = members()
home()
assert members() == baseline
selected("main-term", "main")
assert "err" in request("status", version=2)
if env.get("NX087_CASES") == "integrated" and env.get("NX087_SCENARIO") == "proxy":
    import contextlib
    import socketserver
    import threading

    # Each watcher gets the same test compositor. Keep tokens in memory only.
    path = env["UMBRIEL_RUNTIME_DIR"] + "/relay.sock"
    trace = []
    accepted = []
    auth = {}
    fired = threading.Event()
    resume = threading.Event()

    class Relay(socketserver.StreamRequestHandler):
        def handle(self):
            line = self.rfile.readline(65536)
            if not line:
                return
            payload = json.loads(line)
            op = payload.get("op", payload["cmd"])
            assert op in ("subscribe", "outputs", "workspaces", "status", "reserve", "apply")
            trace.append(op)
            if op == "apply" and fault == "drop" and not fired.is_set():
                fired.set()
                return
            with socket.socket(socket.AF_UNIX) as upstream:
                upstream.connect(env["UMBRIEL_SOCKET"])
                upstream.settimeout(3 if op != "subscribe" else None)
                if op == "apply" and timing == "before" and not accepted:
                    choose()
                upstream.sendall(line)
                with upstream.makefile("rb") as stream:
                    if op == "subscribe":
                        try:
                            for event in stream:
                                self.wfile.write(event)
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                        return
                    response = stream.readline(1048576)
                    body = json.loads(response)["ok"]
                    if op == "reserve":
                        auth.update(token=body["token"], session=payload["state"]["session"])
                    if op == "apply":
                        accepted.append(body["id"])
                        if timing == "during" and len(accepted) == 1:
                            choose()
                    if op == "status" and len(accepted) == 1 and timing == "after" and not fired.is_set():
                        choose()
                        fired.set()
                    if not fired.is_set() and (op == fault or (fault == "readback" and op == "status" and accepted)):
                        fired.set()
                        if fault == "readback":
                            resume.wait(4)
                        return
                    self.wfile.write(response)

    class Server(socketserver.ThreadingUnixStreamServer):
        daemon_threads = True

    @contextlib.contextmanager
    def watcher():
        with (out / "proxy.log").open("a") as log:
            proc = subprocess.Popen([sys.executable, "-B", env["NX087_ADAPTER"], "watch", "--primary", h1],
                                    env={**env, "UMBRIEL_SOCKET": path, "XDG_RUNTIME_DIR": env["UMBRIEL_RUNTIME_DIR"]},
                                    stdout=log, stderr=log)
            try:
                yield proc
            finally:
                proc.terminate()
                proc.wait(timeout=4)

    def reset():
        for name in names[5:]:
            if status()["state"]["bindings"][name][1] != h1:
                msg("workspace-move-to-output", h1, name)
        msg("workspace-switch", "main-term")
        trace.clear()
        accepted.clear()
        fired.clear()
        resume.clear()

    def split():
        return all(pair[1] == (h2 if name.startswith("ext-") else h1)
                   for name, pair in status()["state"]["bindings"].items())

    def verified():
        wait(lambda: len(accepted) == 3 and split())
        wait(lambda: trace[-1] == "status")
        assert len(set(accepted)) == 3 and members() == baseline
        with (out / "transfers.jsonl").open("a") as log:
            print(json.dumps([fault, timing, target, accepted, trace]), file=log)

    timing = target = None
    with Server(path, Relay) as relay:
        threading.Thread(target=relay.serve_forever, daemon=True).start()
        for fault in ("reserve", "drop", "apply", "readback"):
            reset()
            with watcher():
                assert fired.wait(5)
                if fault != "readback":
                    wait(lambda: trace[-1] == "status")
            resume.set()
            old = dict(auth)
            with watcher() as proc:
                if fault in ("reserve", "drop"):
                    time.sleep(11)
                    assert proc.poll() is None and not accepted and status()["pending"]
                    assert trace.count("reserve") == 1 and trace.count("status") >= 4
                    output("destroy")
                    output("create")
                    assert "err" in request("apply", **old)
                else:
                    assert "err" in request("apply", **old)
                verified()
        fault = None
        for timing in ("before", "during", "after"):
            for code, target, recipient in ((7, "ext-term", "term"), (8, "ext-browser", "browser"),
                                             (9, "ext-code", None), (0, "chat", "chat"), (0, "main-term", "main")):
                def choose():
                    if code:
                        key(code)
                    elif target == "chat":
                        msg("workspace-switch", target)
                reset()
                with watcher():
                    verified()
                    selected(target, recipient)
        # Keep the real watcher subscribed across a native displaced return.
        timing = None
        with watcher():
            wait(lambda: trace.count("subscribe") >= 2)
            before = status()["attempt"]
            output("destroy")
            key(7)
            selected("ext-term", "term")
            output("create")
            time.sleep(1)
            assert split() and status()["attempt"] == before
            selected("ext-term", "term")
        relay.shutdown()
    sys.exit(0)

if debug and env.get("NX087_INCIDENT") == "1":
    def fixture(name):
        return request("fixture", fault=name)["ok"]

    for source, extra in (("ext-term", 3), ("ext-browser", 5)):
        msg("workspace-switch", source)
        for n in range(extra):
            spawn(source + str(n))
    with open(env["UMBRIEL_CONFIG"], "a") as config:
        for alias in ("test-term", "test-browser"):
            print(f'\n[[workspace]]\nname = "{alias}"\nhome_output = "{h1}"\npersistent = true', file=config)
    msg("config-reload")
    msg("workspace-switch", "main-term")
    original = members()
    assert len(original) == 12
    for name, count in (("ext-term", 4), ("ext-browser", 6)):
        ws, = [v["id"] for v in rows("workspaces") if v["name"] == name]
        assert sum(v[0] == ws for v in original.values()) == count
    valid = status()["state"]

    def held(fault, expected):
        fixture(fault)
        before = rows("workspaces")
        assert not status()["ready"]
        assert "err" in request("reserve", state=valid, name="ext-term", destination=h2)
        home()
        assert rows("workspaces") == before and members() == expected
        record("held-" + fault)

    held("pairs", original)
    selected("main-term", "main")
    fixture("clear")
    held("one", original)
    # A failed repair supplies no proof of recovery.
    assert not status()["ready"] and members() == original
    fixture("clear")
    assert status()["ready"] and members() == original
    msg("workspace-switch", "test-term")
    spawn("other-copy")
    msg("workspace-switch", "main-term")
    held("pairs", members())
    fixture("clear")
    assert status()["ready"]
    assert all(members()[i] == v for i, v in original.items())
    record("controlled-recovery")
    sys.exit(0)
if debug:
    # The isolated fault build alone supplies these operations.
    for fault in ("missing", "parked", "ambiguous"):
        assert request("fixture", fault=fault)["ok"]
        before = rows("workspaces")
        key(9)
        assert before == rows("workspaces")
        assert not status()["ready"], fault
        selected("main-term", "main")
        key(7)
        selected("ext-term", "term")
        msg("workspace-switch", "main-term")
        assert request("fixture", fault="clear")["ok"]

if debug:
    def session_activity(expected):
        before = status()
        assert before["ready"] and before["pending"] and before["status"] == expected
        # Exercise the placement callback for both deactivation and reactivation.
        for _ in range(2):
            assert request("fixture", fault="session-activity")["ok"]
            assert status() == {**before, "ready": False}
            time.sleep(.3)
            assert not status()["ready"]
        wait(lambda: status()["ready"])
        msg("config-reload")
        assert status() == before
        assert "err" in request("reserve", state=before["state"], name="ext-term", destination=h2)
        assert members() == baseline
        record("session-held-" + expected)

    old = reserve("ext-term")
    session_activity("reserved")
    assert request("fixture", fault="fallback")["ok"]
    assert "err" in request("apply", **old)
    assert request("fixture", fault="clear")["ok"]
    session_activity("uncertain")
    assert "err" in request("apply", **old)
    selected("main-term", "main")
    generation = status()["state"]["generation"]
    output("destroy")
    output("create")
    after = status()
    assert not after["pending"] and after["state"]["generation"] >= generation + 2
    assert "err" in request("apply", **old)

old = reserve("ext-term")
msg("config-reload")
time.sleep(10.2)
assert status()["pending"]
output("destroy")
output("create")
assert "err" in request("apply", **old)
assert members() == baseline
old = reserve("ext-code")
msg("workspace-move-to-output", h2, "ext-code")
assert not status()["pending"]
assert "err" in request("apply", **old)
msg("workspace-move-to-output", h1, "ext-code")
msg("workspace-switch", "main-term")
for code, name, recipient in zip((7, 8, 9), names[5:], ("term", "browser", None)):
    auth = reserve(name)
    key(code)
    assert "err" in request("apply", token=auth["token"], session="old")
    reply = request("apply", **auth)["ok"]
    assert "err" in request("apply", **auth)
    run("settle")
    selected(name, recipient)
    observed = status()
    assert not observed["pending"] and observed["state"]["bindings"][name] == [reply["id"], h2]
    assert members() == baseline

# Repeat the three corrections with selections on either side of readback.
for timing in ("before", "after", "none"):
    for name in names[5:]:
        msg("workspace-move-to-output", h1, name)
    msg("workspace-switch", "main-term")
    for name in names[5:]:
        auth = reserve(name)
        reply = request("apply", **auth)["ok"]
        if name == "ext-term" and timing == "before":
            key(7)
        verified = status()
        assert not verified["pending"] and verified["state"]["bindings"][name] == [reply["id"], h2]
        if name == "ext-term" and timing == "after":
            key(7)
        if timing == "none":
            selected("main-term", "main")
        else:
            selected("ext-term", "term")
        assert members() == baseline
switches()
for code, name, recipient in ((7, "ext-term", "term"), (8, "ext-browser", "browser"),
                              (9, "ext-code", None), (None, "chat", "chat")):
    output("destroy")
    if code:
        key(code)
    else:
        msg("workspace-switch", name)
    selected(name, recipient)
    output("create")
    selected(name, recipient)
    assert all(status()["state"]["bindings"][n][1] == h2 for n in names[5:])
    assert members() == baseline

output("destroy")
home()
assert members() == baseline
switches()
key(7)
spawn("tab")
msg("window-consume-left")
msg("column-set-display", "tabbed")
spawn("float")
msg("window-toggle-floating")
msg("window-minimize")
spawn("scratch")
msg("window-move-to-scratchpad")
spawn("pin")
msg("window-toggle-floating")
msg("window-toggle-pinned")
spawn("parent")
spawn("dialog", "parent")
key(8)
msg("window-toggle-fullscreen")
msg("workspace-switch", "chat")
wait(lambda: status()["ready"])
mixed = rows("windows")
for flag in ("tab_hidden", "minimized", "fullscreen", "pinned", "scratchpad", "parent"):
    assert any(w[flag] for w in mixed), flag
before = members()
bindings = status()["state"]["bindings"]
mapping = {bindings[n][0]: bindings[m][0] for n, m in zip(names[5:], names[:3])}
expected = {i: ((mapping.get(v[0], v[0]), *v[1:]) if not v[3] and not v[4] else v)
            for i, v in before.items()}
record("mixed")
if debug:
    ledger = request("fixture", fault="ledger")["ok"]
    assert any(v["children"] for v in ledger.values())
    assert any(v["pin"] for v in ledger.values()) and any(v["pad"] for v in ledger.values())
    (out / "ownership.json").write_text(json.dumps(ledger))
if debug:
    for fault in ("lock", "restore", "launch", "moving", "displaced", "missing", "ambiguous"):
        assert request("fixture", fault=fault)["ok"]
        home()
        assert members() == before
        assert request("fixture", fault="clear")["ok"]
    assert request("fixture", fault="interrupt")["ok"]
    home()
    partial = members()
    assert partial.keys() == before.keys() and partial != before and partial != expected
    assert "Consolidation incomplete" in Path(env["UMBRIEL_LOG"]).read_text()
    spawn("after-interrupt")
    launched = next(w for w in rows("windows") if w["title"] == "after-interrupt")
    assert launched["workspace"] == bindings["chat"][0]
    clients["after-interrupt"].terminate()
    wait(lambda: all(w["id"] != launched["id"] for w in rows("windows")))
    run("settle")
    assert members() == partial
    assert request("fixture", fault="clear")["ok"]
home()
record("batch")
if debug:
    assert request("fixture", fault="ledger")["ok"] == ledger
assert members() == expected, (members(), expected)
selected("chat", "chat")
home()
assert members() == expected
output("create")
for i, v in members().items():
    if not v[3] and not v[4]:
        assert v == expected[i]
key(9)
spawn("fresh")
output("destroy")
key(9)
wait(lambda: status()["ready"])
home()
selected("ext-code", None)
assert next(w for w in rows("windows") if w["title"] == "fresh")["workspace"] == bindings["main-code"][0]
output("create")
assert next(w for w in rows("windows") if w["title"] == "fresh")["workspace"] == bindings["main-code"][0]
# New work alone follows ext-code. A sole external must never be
# mistaken for the declared laptop, even after the quiet period.
key(9)
spawn("new-code")
new_id = next(w["id"] for w in rows("windows") if w["title"] == "new-code")
output("destroy")
output("create")
assert members()[new_id][0] == bindings["ext-code"][0]
run("output-destroy", h1)
run("settle")
wait(lambda: status()["ready"])
only_external = members()
assert all(pair[1] == h2 for pair in status()["state"]["bindings"].values())
home()
assert members() == only_external
key(9)
selected("ext-code", "new-code")
spawn("after-refusal")
assert next(w for w in rows("windows") if w["title"] == "after-refusal")["workspace"] == bindings["ext-code"][0]
record("done")
diagnostics = [line.split("Consolidation ")[-1] for line in Path(env["UMBRIEL_LOG"]).read_text().splitlines()
               if "Consolidation " in line]
assert "already empty" in diagnostics and "refused" in diagnostics and "moved 1" in diagnostics
(out / "diagnostics").write_text("\n".join(diagnostics))
PY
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
  if [[ $mode != identity ]]; then
    printf '\n[keybinds]\n'
    for digit in 6 7 8; do
      printf '"Mod+%s" = { action = "workspace-switch-existing %s", repeat = false }\n' "$digit" "${names[digit-1]}"
    done
    printf '"Mod+Ctrl+Home" = { action = "consolidate-external", repeat = false }\n'
  fi
} >> "$UMBRIEL_CONFIG"
"$UMBRIEL" config validate -c "$UMBRIEL_CONFIG" > "$dir/validation" 2>&1
msg config-reload
"$UMBRIEL" workspaces --json | jq 'map(select(.named) | {name,id}) | sort_by(.name)' > "$dir/ids"
: > "$dir/clients"
snapshot declared "${online[@]}"
if [[ $mode == native ]]; then
  native_cases
  exit 0
fi
if [[ $mode == integrated && $scenario == proxy ]]; then
  [[ $NX087_ADAPTER == /* && -f $NX087_ADAPTER ]]
  [[ $UMBRIEL_RUNTIME_DIR == /tmp/umv.* && ! -L $UMBRIEL_RUNTIME_DIR ]]
  [[ -O $UMBRIEL_SOCKET && -O $UMBRIEL_RUNTIME_DIR && ! -L $UMBRIEL_SOCKET ]]
  native_cases
  exit 0
fi
if [[ $mode == integrated ]]; then
  start_watcher
fi
"$UMBRIEL" subscribe workspaces > "$dir/events.jsonl" &

for pair in ext-term:a ext-term:b ext-browser:c; do
  name=${pair%:*}
  title=nx087-${pair#*:}
  if [[ $pair != ext-term:b ]]; then
    msg workspace-switch "$name"
  fi
  if [[ $mode == integrated ]]; then
    "$UMBRIEL_SEAT_LOG_CLIENT" "$title" > "$dir/$title.log" 2>&1 &
  else
    "$UMBRIEL_UNMAP_CLIENT" "$title" 600 400 >/dev/null 2>&1 &
  fi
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

if [[ $mode == integrated ]]; then
  target=$h2
  if [[ $scenario == replacement ]]; then target=$h3; fi
  await_split "$target"
  integrated_keys "$target"
  if [[ $scenario == forward ]]; then
    env -u UMBRIEL_SOCKET -u WAYLAND_DISPLAY NX087_SCENARIO=proxy \
      bash "$UMBRIEL_REPO/tests/harness/check.sh" "$UMBRIEL" workspace/nx087_resume_identity
  fi
fi

# Each independent order needs a clean compositor, including its parked state.
if [[ $scenario == forward ]]; then
  for child in reverse replacement cycles last-close external-only; do
    env -u UMBRIEL_SOCKET -u WAYLAND_DISPLAY NX087_SCENARIO="$child" \
      bash "$UMBRIEL_REPO/tests/harness/check.sh" "$UMBRIEL" workspace/nx087_resume_identity
  done
fi
