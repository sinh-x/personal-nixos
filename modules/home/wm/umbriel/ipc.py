#!/usr/bin/env python3
"""Bounded, typed IPC for the Drgnfly Umbriel session. Never evaluate window titles."""

import argparse
import contextlib
import fcntl
import json
import os
import re
import select
import shlex
import socket
import stat
import subprocess
import sys
import time
import unicodedata


NAMES = ("main-term", "main-browser", "main-code", "chat", "email", "ext-term", "ext-browser", "ext-code")
# NX-084: only roaming external names may have a redundant laptop declaration retired.
RECOVERABLE = ("ext-term", "ext-browser", "ext-code")
GUARD_FLAGS = ("named", "active", "previous", "transferred", "displaced", "declaration", "launch_reserved",
               "layout_override")
GUARD_COUNTS = ("window_count", "view_count")
NATIVE_REASON = re.compile(r"[a-z' ]{1,80}")
BROWSERS = frozenset(("vivaldi", "vivaldi-stable", "zen", "zen-twilight", "google-chrome", "google-chrome-stable", "com.google.chrome"))
MAX_REPLY = 1024 * 1024
SETTLE_SECONDS = 0.5
RETRY_SECONDS = 5
IPC_ERRORS = (OSError, ValueError, RecursionError)


class InvalidState(RuntimeError):
    pass


def identifier(value):
    if (not isinstance(value, str) or not value or len(value) > 512
            or any(unicodedata.category(c).startswith("C") for c in value)):
        raise InvalidState("invalid opaque identifier")
    return value


def inventory(value, key, fields):
    if not isinstance(value, list) or len(value) > 4096:
        raise InvalidState("invalid inventory")
    seen = set()
    for entry in value:
        if not isinstance(entry, dict) or not fields <= entry.keys():
            raise InvalidState("incomplete inventory entry")
        item_id = identifier(entry[key])
        if item_id in seen:
            raise InvalidState("duplicate inventory identifier")
        seen.add(item_id)
    return value


class IPC:
    def __init__(self):
        self.path = os.environ.get("UMBRIEL_SOCKET")
        if not self.path:
            runtime = os.environ["XDG_RUNTIME_DIR"]
            display = identifier(os.environ["WAYLAND_DISPLAY"])
            if "/" in display:
                raise InvalidState("invalid Wayland display name")
            self.path = f"{runtime}/umbriel-{display}.sock"

    def exchange(self, payload):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(3)
            connection.connect(self.path)
            connection.sendall((json.dumps(payload) + "\n").encode())
            with connection.makefile("rb") as stream:
                line = stream.readline(MAX_REPLY + 1)
            if len(line) > MAX_REPLY or not line.endswith(b"\n"):
                raise InvalidState("oversized or incomplete IPC reply")
        return json.loads(line)

    def request(self, payload):
        reply = self.exchange(payload)
        if not isinstance(reply, dict) or set(reply) != {"ok"}:
            raise InvalidState("compositor rejected request or returned invalid JSON")
        return reply["ok"]

    def guarded(self, command, args):
        """A guarded native command: ("ok", value) or ("refused", reason). Anything else is unconfirmed."""
        reply = self.exchange({"cmd": command, "args": args})
        if isinstance(reply, dict) and set(reply) == {"ok"}:
            return "ok", reply["ok"]
        if (isinstance(reply, dict) and set(reply) == {"err", "generation"} and isinstance(reply["err"], str)
                and reply["err"].startswith("refused: ") and type(reply["generation"]) is int):
            return "refused", reply["err"][len("refused: "):]
        raise InvalidState("compositor rejected request or returned invalid JSON")

    def query(self, command):
        return self.request({"cmd": command})

    def action(self, action, **fields):
        return self.request({"cmd": "action", "action": action, **fields})

    @contextlib.contextmanager
    def subscribe(self):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.settimeout(3)
            connection.connect(self.path)
            connection.sendall(b'{"cmd":"subscribe","events":["outputs","workspaces"]}\n')
            connection.setblocking(False)
            yield EventFeed(connection)


class EventFeed:
    """Read bounded JSON lines without losing partial frames at a settle timer."""

    def __init__(self, connection):
        self.connection = connection
        self.buffer = bytearray()
        self.partial_since = None

    def next_event(self, timeout):
        deadline = time.monotonic() + timeout
        while True:
            end = self.buffer.find(b"\n") + 1
            if end:
                if end > MAX_REPLY:
                    raise InvalidState("oversized event")
                line = self.buffer[:end]
                del self.buffer[:end]
                self.partial_since = time.monotonic() if self.buffer else None
                message = json.loads(line)
                if (not isinstance(message, dict) or message.get("event") not in ("outputs", "workspaces")
                        or "data" not in message):
                    raise InvalidState("invalid placement event")
                return message["event"], message["data"]
            if len(self.buffer) >= MAX_REPLY:
                raise InvalidState("oversized event")
            now = time.monotonic()
            if self.partial_since is not None and now - self.partial_since >= 3:
                raise InvalidState("incomplete event")
            readable, _, _ = select.select([self.connection], [], [], max(0, deadline - now))
            if not readable:
                return None
            try:
                chunk = self.connection.recv(min(65536, MAX_REPLY - len(self.buffer)))
            except BlockingIOError:
                return None
            if not chunk:
                raise InvalidState("placement event feed closed")
            if not self.buffer:
                self.partial_since = now
            self.buffer.extend(chunk)


def outputs(ipc):
    result = inventory(ipc.query("outputs"), "name", {"name", "enabled", "focused", "active_workspace"})
    for entry in result:
        if type(entry["enabled"]) is not bool or type(entry["focused"]) is not bool:
            raise InvalidState("invalid output flags")
    return [entry for entry in result if entry["enabled"]]


def topology(ipc):
    return tuple(sorted(entry["name"] for entry in outputs(ipc)))


def placement_projection(value):
    # Keep capture/interactive output parsing separate. Config identity stays in
    # memory only; never include raw output snapshots in diagnostics.
    result = []
    for entry in inventory(value, "name", {"name", "enabled"}):
        enabled = entry["enabled"]
        if type(enabled) is not bool:
            raise InvalidState("invalid placement output flag")
        identity = entry.get("config_name")
        if identity is not None and identity != "":
            identity = identifier(identity)
        mode = None
        if enabled:
            modes = entry.get("modes")
            if isinstance(modes, list) and all(
                isinstance(item, dict) and type(item.get("current")) is bool for item in modes
            ):
                current = [item for item in modes if item["current"]]
                if len(current) == 1:
                    size = (current[0].get("width"), current[0].get("height"))
                    if all(type(dimension) is int and dimension > 0 for dimension in size):
                        mode = size
        result.append((entry["name"], identity or None, enabled, mode))
    return tuple(sorted(result))


def placement_targets(projection, primary):
    enabled = {name: mode for name, _, active, mode in projection if active}
    if not enabled:
        raise InvalidState("no enabled placement output")
    if None in enabled.values():
        raise InvalidState("enabled output lacks an unambiguous active mode")
    external = [name for name in enabled if name != primary]

    # No guess from advertised modes, scaled geometry, or focus.
    def rank(name):
        width, height = enabled[name]
        return (-width * height, name)

    destination = min(external, key=rank) if external else primary
    return {name: destination if name.startswith("ext-") or primary not in enabled else primary for name in NAMES}


class TopologySettle:
    def __init__(self):
        self.projection = None
        self.due = None

    def observe(self, projection, now):
        if projection != self.projection:
            self.projection = projection
            # Preserve intermediate edges, even if the final projection equals
            # the previous verified one (e.g. unplug/replug on one connector).
            self.due = now + SETTLE_SECONDS

    def ready(self, now):
        return self.due is not None and now >= self.due


def workspaces(ipc):
    return workspace_inventory(ipc.query("workspaces"))


def workspace_inventory(value):
    result = inventory(value, "id", {"id", "name", "named", "index", "output", "focused"})
    for entry in result:
        identifier(entry["output"])
        identifier(entry["name"])
        if type(entry["named"]) is not bool or type(entry["focused"]) is not bool:
            raise InvalidState("invalid workspace flags")
        if type(entry["index"]) is not int or entry["index"] < 1:
            raise InvalidState("invalid workspace position")
    return result


def resolve_named(entries, name):
    if name not in NAMES:
        raise InvalidState("unknown named workspace")
    matches = [entry for entry in entries if entry["named"] and entry["name"] == name]
    if len(matches) != 1:
        raise InvalidState(f"missing or ambiguous named workspace: {name}")
    return matches[0]


def named(ipc, name):
    return resolve_named(workspaces(ipc), name)


def focus_workspace(ipc, workspace):
    ipc.action("workspace-switch", workspace=workspace["name"], output=workspace["output"])


def route(ipc, name, move=False):
    before = topology(ipc)
    workspace = named(ipc, name)
    if workspace["output"] not in before or topology(ipc) != before:
        raise InvalidState("topology changed before workspace action")
    ipc.action("column-move-to-workspace" if move else "workspace-switch",
               workspace=name, output=workspace["output"])


def smart_spawn(ipc, kind, primary="eDP-1", browser=None):
    if kind not in ("terminal", "browser"):
        raise InvalidState("unknown launch kind")
    initial = outputs(ipc)
    signature = tuple(sorted(entry["name"] for entry in initial))
    focused = [entry for entry in initial if entry["focused"]]
    if len(focused) != 1:
        raise InvalidState("no unambiguous focused output")
    external = sorted(entry["name"] for entry in initial if entry["name"] != primary)
    prefix = "ext-" if focused[0]["name"] == primary and external else "main-"
    target = named(ipc, prefix + ("term" if kind == "terminal" else "browser"))
    if target["output"] not in signature or topology(ipc) != signature:
        raise InvalidState("topology changed before launch routing")
    argv = ["ghostty"] if kind == "terminal" else shlex.split(browser or "zen-twilight")
    if not argv or any("\x00" in word for word in argv):
        raise InvalidState("invalid application command")
    focus_workspace(ipc, target)
    # Requery after focus/hotplug. A stale action may have partially changed focus,
    # but must not launch into an unresolved or substituted destination.
    current = outputs(ipc)
    destination = named(ipc, target["name"])
    focused = [entry for entry in current if entry["focused"]]
    if (tuple(sorted(entry["name"] for entry in current)) != signature
            or destination["id"] != target["id"] or destination["output"] != target["output"]
            or len(focused) != 1 or focused[0]["name"] != target["output"]
            or focused[0]["active_workspace"] != target["id"]):
        raise InvalidState("launch destination changed; application was not started")
    # Only program argv is quoted into the compositor's documented shell spawn;
    # titles, selected IDs and output names never become shell commands.
    ipc.action("spawn", command=shlex.join(argv))


def windows(ipc):
    return inventory(ipc.query("windows"), "id", {"id", "app_id", "title", "workspace", "column", "row", "floating"})


def eligible(entry, kind):
    app = entry["app_id"]
    if not isinstance(app, str):
        raise InvalidState("invalid app identity")
    return kind == "all" or (kind == "browser" and app.lower() in BROWSERS) or (kind == "ghostty" and app == "com.mitchellh.ghostty")


def label(value):
    if not isinstance(value, str) or not value:
        return "[Untitled]"
    return "".join(" " if unicodedata.category(c).startswith("C") or c in "\u2028\u2029" else c for c in value)[:400]


def select_window(ipc, kind, run=subprocess.run):
    if kind not in ("all", "browser", "ghostty"):
        raise InvalidState("unknown selector")
    choices = [entry for entry in windows(ipc) if eligible(entry, kind)]
    if not choices:
        return
    text = "".join(f"[{index + 1}] {label(entry['app_id'])}: {label(entry['title'])}\n" for index, entry in enumerate(choices))
    selected = run(["rofi", "-dmenu", "-no-custom", "-format", "i", "-p", kind.title(),
                    "-theme", os.path.expanduser("~/.config/niri/rofi/ghostty_switcher.rasi")],
                   input=text, capture_output=True, text=True, check=False)
    if selected.returncode != 0:
        return
    choice = next((entry for index, entry in enumerate(choices) if selected.stdout == f"{index}\n"), None)
    if choice is None:
        return
    current = [entry for entry in windows(ipc) if entry["id"] == choice["id"]]
    if len(current) != 1 or current[0]["app_id"] != choice["app_id"] or not eligible(current[0], kind):
        return
    ipc.action("window-focus", window=choice["id"])


def column_context(ipc):
    focused = ipc.query("focused-window")
    if not isinstance(focused, dict):
        raise InvalidState("invalid focused window")
    identifier(focused.get("id"))
    candidates = windows(ipc)
    current = next((entry for entry in candidates if entry["id"] == focused["id"]), None)
    if current is None or current["floating"] is not False:
        raise InvalidState("focused window is not in a tiled column")
    tiled = [entry for entry in candidates if entry["workspace"] == current["workspace"] and entry["floating"] is False]
    for entry in tiled:
        if type(entry["column"]) is not int or type(entry["row"]) is not int or min(entry["column"], entry["row"]) < 0:
            raise InvalidState("layout has no stable column/row order")
    positions = [(entry["column"], entry["row"]) for entry in tiled]
    if len(set(positions)) != len(positions):
        raise InvalidState("ambiguous column/row order")
    return current, sorted(tiled, key=lambda entry: (entry["column"], entry["row"]))


def traverse(ipc, step):
    current, ordered = column_context(ipc)
    index = next(index for index, entry in enumerate(ordered) if entry["id"] == current["id"])
    target = index + step
    if 0 <= target < len(ordered):
        ipc.action("window-focus", window=ordered[target]["id"])


def expel_bottom(ipc):
    current, ordered = column_context(ipc)
    column = [entry for entry in ordered if entry["column"] == current["column"]]
    if len(column) < 2:
        return
    bottom = column[-1]
    ipc.action("window-focus", window=bottom["id"])
    check, fresh = column_context(ipc)
    fresh_column = [entry for entry in fresh if entry["column"] == current["column"]]
    if check["id"] != bottom["id"] or [entry["id"] for entry in fresh_column] != [entry["id"] for entry in column]:
        raise InvalidState("column changed before expel")
    ipc.action("window-consume-or-expel-right")


def named_inventory(entries):
    return {name: resolve_named(entries, name) for name in NAMES}


def bindings(entries):
    return {name: (entry["id"], entry["output"]) for name, entry in entries.items()}


def placement_snapshot(ipc, projection):
    entries = workspaces(ipc)
    current = named_inventory(entries)
    if placement_projection(ipc.query("outputs")) != projection:
        raise InvalidState("outputs changed during workspace readback")
    enabled = {name for name, _, active, _ in projection if active}
    for name, workspace in current.items():
        if workspace["output"] not in enabled:
            raise InvalidState(f"workspace has no enabled source: {name}")
    focused = [entry["id"] for entry in entries if entry["focused"]]
    return current, focused[0] if len(focused) == 1 else None


def verify_targets(current, targets):
    for name, target in targets.items():
        if current[name]["output"] != target:
            raise InvalidState(f"workspace has not reached placement target: {name}")


def guard_inventory(value):
    if not isinstance(value, dict) or set(value) != {"generation", "workspaces"}:
        raise InvalidState("invalid recovery inventory")
    generation = value["generation"]
    if type(generation) is not int or generation < 0:
        raise InvalidState("invalid recovery inventory")
    entries = inventory(value["workspaces"], "id", {"id", "name", "index", "output", *GUARD_FLAGS, *GUARD_COUNTS})
    for entry in entries:
        identifier(entry["output"])
        identifier(entry["name"])
        if (any(type(entry[flag]) is not bool for flag in GUARD_FLAGS)
                or any(type(entry[count]) is not int or entry[count] < 0 for count in GUARD_COUNTS)):
            raise InvalidState("invalid recovery inventory")
    return generation, entries


def duplicate_groups(entries):
    groups = {}
    for entry in entries:
        if entry["named"]:
            groups.setdefault(entry["name"], []).append(entry)
    return {name: copies for name, copies in groups.items() if len(copies) > 1}


def recovery_candidate(generation, entries, projection, targets, primary):
    """Pre-qualify one redundant declaration. The compositor re-checks every guard in one turn."""
    groups = duplicate_groups(entries)
    if len(groups) != 1:
        raise InvalidState("duplicate workspace names are not one recoverable group")
    ((name, copies),) = groups.items()
    if name not in RECOVERABLE or len(copies) != 2:
        raise InvalidState(f"duplicate named workspace is not recoverable: {name}")
    for other in NAMES:
        if other != name and sum(entry["named"] and entry["name"] == other for entry in entries) != 1:
            raise InvalidState(f"missing or ambiguous named workspace: {other}")
    enabled = {output for output, _, active, _ in projection if active}
    target = targets[name]
    if primary not in enabled or target == primary:
        raise InvalidState(f"duplicate named workspace has no external owner: {name}")
    survivors = [entry for entry in copies if entry["output"] == target]
    redundant = [entry for entry in copies if entry["output"] == primary]
    if len(survivors) != 1 or len(redundant) != 1:
        raise InvalidState(f"duplicate named workspace is not split between target and laptop: {name}")
    survivor, extra = survivors[0], redundant[0]
    # Lineage comes from native flags set by real materialization/transfer, never from equal names.
    if not survivor["transferred"] or survivor["displaced"] or survivor["view_count"] < 1:
        raise InvalidState(f"survivor is not a proven work-bearing transferred owner: {name}")
    if (not extra["declaration"] or extra["view_count"] or extra["window_count"]
            or any(extra[flag] for flag in ("transferred", "displaced", "active", "previous", "launch_reserved",
                                            "layout_override"))):
        raise InvalidState(f"duplicate is not a proven inert declaration: {name}")
    request = (name, survivor["id"], survivor["output"], extra["id"], extra["output"], str(generation))
    return request, survivor


class DeclarationRecovery:
    """At most one native retirement per qualifying state. Never replay an unconfirmed or refused request."""

    def __init__(self):
        self.attempted = None

    def reconcile(self, ipc, projection, targets, primary):
        try:
            generation, entries = guard_inventory(ipc.query("workspace-inventory"))
        except InvalidState:
            # Stock compositor or malformed reply: block as before, with no fallback action.
            raise InvalidState("duplicate named workspace; native recovery unavailable") from None
        if not duplicate_groups(entries):
            return None
        request, survivor = recovery_candidate(generation, entries, projection, targets, primary)
        name, survivor_id, survivor_output, redundant_id, _, _ = request
        # The generation is part of the request: any native workspace or output change makes a fresh one.
        if self.attempted == (projection, request):
            raise InvalidState(f"unconfirmed recovery; refusing unchanged replay: {name}")
        self.attempted = (projection, request)
        status, detail = ipc.guarded("workspace-retire-redundant", list(request))
        if status == "refused":
            reason = detail if NATIVE_REASON.fullmatch(detail) else "unrecognized reason"
            raise InvalidState(f"native recovery refused ({reason}): {name}")
        if (not isinstance(detail, dict) or detail.get("retired_id") != redundant_id
                or detail.get("survivor_id") != survivor_id or detail.get("survivor_output") != survivor_output):
            raise InvalidState(f"unconfirmed recovery reply: {name}")
        _, after = guard_inventory(ipc.query("workspace-inventory"))
        kept = [entry for entry in after if entry["id"] == survivor_id]
        if (duplicate_groups(after) or len(kept) != 1
                or any(kept[0][field] != survivor[field]
                       for field in ("name", "named", "output", "transferred", "view_count", "window_count"))):
            raise InvalidState(f"recovery readback failed: {name}")
        self.attempted = None
        return name


class WorkspaceMoves:
    def __init__(self, log=None):
        self.uncertain = None
        self.recovery = DeclarationRecovery()
        self.log = log

    def reconcile(self, ipc, projection, primary):
        targets = placement_targets(projection, primary)
        if any(name in NAMES for name in duplicate_groups(workspaces(ipc))):
            retired = self.recovery.reconcile(ipc, projection, targets, primary)
            if retired is not None and self.log is not None:
                self.log(f"retired redundant declaration: {retired}")
        current, focus = placement_snapshot(ipc, projection)
        expected = bindings(current)
        original = next((name for name, (ws_id, _) in expected.items() if ws_id == focus), None)
        restore = original is not None
        moved = False
        if self.uncertain is not None:
            previous, name, binding = self.uncertain
            if (previous, binding) == (projection, expected[name]):
                raise InvalidState(f"unconfirmed native move; refusing unchanged replay: {name}")
            self.uncertain = None

        for name, target in targets.items():
            ws_id, source = expected[name]
            if source == target:
                continue
            # Each iteration starts with a fresh all-name readback (the preflight
            # or the previous move's readback). Native actions can still race it.
            self.uncertain = (projection, name, (ws_id, source))
            ipc.action("workspace-move-to-output", destination=target, workspace=name, output=source)
            current, next_focus = placement_snapshot(ipc, projection)
            expected[name] = (ws_id, target)
            observed = bindings(current)
            if observed[name] == expected[name]:
                self.uncertain = None
            for candidate in NAMES:
                if observed[candidate] != expected[candidate]:
                    raise InvalidState(f"workspace identity or output changed during move: {candidate}")
            # Focus may be unchanged or follow the moved workspace. Anything
            # else is not ours to undo, including ambiguous focus.
            restore = restore and next_focus is not None and next_focus in (focus, ws_id)
            focus = next_focus
            moved = True

        verify_targets(current, targets)
        if moved and restore and focus != current[original]["id"]:
            focus_workspace(ipc, current[original])
            after, _ = placement_snapshot(ipc, projection)
            if bindings(after) != expected:
                raise InvalidState("workspace bindings changed during focus restoration")


@contextlib.contextmanager
def routing_lock(*, nonblocking=False):
    runtime = os.environ.get("XDG_RUNTIME_DIR", "")
    if not os.path.isabs(runtime):
        raise InvalidState("missing absolute private runtime")
    directory = os.open(runtime, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or info.st_mode & 0o077:
            raise InvalidState("unsafe runtime directory")
        fd = os.open("nx077-routing.lock", os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600, dir_fd=directory)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1 or info.st_mode & 0o077:
                raise InvalidState("unsafe routing lock")
            fcntl.flock(fd, fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0))
            yield
        finally:
            os.close(fd)
    finally:
        os.close(directory)


def placement_diagnostic(error):
    if isinstance(error, InvalidState):
        return str(error)  # fixed messages and configured workspace names only
    if isinstance(error, BlockingIOError):
        return "workspace routing lock is busy"
    return "placement IPC unavailable or malformed"


def journal(message):
    print(f"Umbriel workspaces: {message}", file=sys.stderr, flush=True)


class WorkspaceWatcher:
    def __init__(self, ipc, primary, clock=time.monotonic, log=journal):
        self.ipc = ipc
        self.primary = primary
        self.clock = clock
        self.log = log
        self.settle = TopologySettle()
        self.moves = WorkspaceMoves(log)
        self.availability = None
        self.retry = None
        self.blocked = False
        self.feed_down = False

    def observe(self, event, value):
        now = self.clock()
        if event == "outputs":
            self.settle.observe(placement_projection(value), now)
            if self.feed_down:
                self.log("placement event feed reconnected")
                self.feed_down = False
        elif self.blocked:
            try:
                available = bindings(named_inventory(workspace_inventory(value)))
            except InvalidState:
                available = None
            if available is not None and available != self.availability:
                self.retry = min(self.retry, now + SETTLE_SECONDS)
            self.availability = available

    def due(self):
        return self.settle.due if self.settle.due is not None else self.retry

    def tick(self):
        now = self.clock()
        if self.due() is None or now < self.due():
            return
        try:
            fresh = placement_projection(self.ipc.query("outputs"))
            self.settle.observe(fresh, self.clock())
            if self.settle.due is not None and not self.settle.ready(self.clock()):
                return
            self.settle.due = None
            with routing_lock(nonblocking=True):
                self.moves.reconcile(self.ipc, fresh, self.primary)
        except (InvalidState, *IPC_ERRORS) as error:
            self.settle.due = None
            if not self.blocked:
                self.log(f"placement waiting: {placement_diagnostic(error)}")
                self.blocked = True
            self.retry = self.clock() + RETRY_SECONDS
        else:
            self.retry = None
            self.blocked = False
            self.availability = None
            self.log("verified placement of all eight named workspaces")

    def run_feed(self, feed):
        # Do not treat reconnect as a topology change. If work is still pending,
        # start a fresh quiet window once the initial output snapshot arrives.
        first_output = True
        initial_deadline = self.clock() + RETRY_SECONDS
        while True:
            now = self.clock()
            if first_output and now >= initial_deadline:
                raise InvalidState("no initial output event")
            due = initial_deadline if first_output else self.due()
            timeout = 1 if due is None else max(0, min(1, due - now))
            # Consume queued edges before considering an action. A partial frame
            # also postpones writes until completion or bounded reconnect.
            message = feed.next_event(max(timeout, 0.1) if feed.buffer else timeout)
            if message is not None:
                self.observe(*message)
                if first_output and message[0] == "outputs":
                    first_output = False
                    if self.settle.due is not None or self.retry is not None:
                        self.settle.due = self.clock() + SETTLE_SECONDS
            elif not first_output and not feed.buffer:
                self.tick()

    def watch(self, sleep=time.sleep):
        while True:
            try:
                with self.ipc.subscribe() as feed:
                    self.run_feed(feed)
            except (InvalidState, *IPC_ERRORS) as error:
                if not self.feed_down:
                    self.log(f"placement event feed unavailable; reconnecting: {placement_diagnostic(error)}")
                    self.feed_down = True
                sleep(RETRY_SECONDS)


def startup(ipc, primary, sleep=time.sleep, clock=time.monotonic):
    # The watcher is the only placement writer. Login waits for settled output
    # and reads back its desired placement, independently of Noctalia readiness.
    deadline = clock() + 20
    settle = TopologySettle()
    launching = False
    while True:
        try:
            try:
                projection = placement_projection(ipc.query("outputs"))
                targets = placement_targets(projection, primary)
            except (InvalidState, *IPC_ERRORS):
                settle = TopologySettle()
                raise
            settle.observe(projection, clock())
            if settle.ready(clock()):
                with routing_lock(nonblocking=True):
                    current, _ = placement_snapshot(ipc, projection)
                    verify_targets(current, targets)
                    launching = True
                    for app in ("discord", "signal-desktop", "Telegram", "viber"):
                        ipc.action("spawn", command=app)
                break
            reason = "waiting for stable outputs"
        except (InvalidState, *IPC_ERRORS) as error:
            if launching:  # failures after spawning starts never replay the list
                raise
            reason = placement_diagnostic(error)
        if clock() >= deadline:
            raise InvalidState(f"login app startup skipped: {reason}")
        sleep(0.2)

    sleep(2)  # match Niri's terminal-last policy; this is not app readiness
    with routing_lock(nonblocking=True):
        current, _ = placement_snapshot(ipc, projection)
        target = current["main-term"]
        focus_workspace(ipc, target)
        after, focused = placement_snapshot(ipc, projection)
        if bindings(after) != bindings(current) or focused != target["id"]:
            raise InvalidState("main-term destination changed; Ghostty was not started")
        ipc.action("spawn", command="ghostty")


def interactive(ipc, args):
    if args.command == "select":
        select_window(ipc, args.argument)
        return
    with routing_lock():
        if args.command in ("focus", "move"):
            route(ipc, args.argument, move=args.command == "move")
        elif args.command == "spawn":
            smart_spawn(ipc, args.argument, args.primary, os.environ.get("BROWSER"))
        elif args.command == "tab":
            if args.argument not in ("next", "previous"):
                raise InvalidState("expected next or previous traversal")
            traverse(ipc, 1 if args.argument == "next" else -1)
        elif args.command == "expel":
            expel_bottom(ipc)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("focus", "move", "spawn", "select", "tab", "expel", "startup", "watch"))
    parser.add_argument("argument", nargs="?")
    parser.add_argument("--primary", default="eDP-1")
    args = parser.parse_args()
    if args.command in ("watch", "startup"):
        try:
            ipc = IPC()
            if args.command == "watch":
                WorkspaceWatcher(ipc, args.primary).watch()
            else:
                startup(ipc, args.primary)
        except (InvalidState, KeyError, *IPC_ERRORS) as error:
            journal(placement_diagnostic(error))
            return 1
        return 0
    try:
        interactive(IPC(), args)
    except (OSError, ValueError, KeyError, InvalidState, subprocess.SubprocessError) as error:
        print(f"Umbriel trial adapter: {error}", file=sys.stderr)
        # Only fixed diagnostics, never window titles, enter the notification.
        subprocess.run(["busctl", "--user", "--auto-start=no", "call", "org.freedesktop.Notifications",
                        "/org/freedesktop/Notifications", "org.freedesktop.Notifications", "Notify",
                        "susssasa{sv}i", "Umbriel trial", "0", "", "Umbriel trial",
                        "Desktop action failed; see session log.", "0", "0", "6000"],
                       check=False, capture_output=True, timeout=3)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
