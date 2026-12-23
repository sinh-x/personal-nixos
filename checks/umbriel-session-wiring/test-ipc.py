#!/usr/bin/env python3
"""Negative fixtures for the production IPC adapter; no real desktop calls."""

import contextlib
import copy
import importlib.util
import io
import json
import shlex
import sys
from types import SimpleNamespace
import unittest
from unittest import mock

spec = importlib.util.spec_from_file_location("adapter", sys.argv.pop(1))
adapter = importlib.util.module_from_spec(spec)
spec.loader.exec_module(adapter)


def display(name, width=1920, height=1080, **fields):
    return {"name": name, "enabled": True, "focused": name == "eDP-1", "active_workspace": "ws:main-term",
            "config_name": name + " monitor", "modes": [{"width": width, "height": height, "refresh_mhz": 60000, "current": True}],
            **fields}


def window(identifier, column=0, row=0, app="zen", title="same"):
    return {"id": identifier, "app_id": app, "title": title, "workspace": "main:1",
            "column": column, "row": row, "floating": False}


class Fake:
    def __init__(self, connectors=("eDP-1", "DP-2")):
        self.output_data = [display(name) for name in connectors]
        self.workspace_data = [{"id": f"ws:{name}", "name": name, "named": True,
                                "index": index + 1, "output": "eDP-1", "active": index == 0, "focused": index == 0}
                               for index, name in enumerate(adapter.NAMES)]
        for output in self.output_data:
            output["active_workspace"] = self.workspace_data[0]["id"]
        self.window_data = []
        self.focus_id = None
        self.actions = []
        self.attempt = 0
        self.session = "session"
        self.generation = 1
        self.pending = None
        self.fault = None
        self.requests = []
        self.after_focus = lambda: None
        self.after_move = lambda: None

    def query(self, command):
        if command == "focused-window":
            return next(copy.deepcopy(entry) for entry in self.window_data if entry["id"] == self.focus_id)
        if command not in ("outputs", "workspaces", "windows"):
            # The stock compositor answers unknown commands with {"err": ...}.
            raise adapter.InvalidState("compositor rejected request or returned invalid JSON")
        return copy.deepcopy({"outputs": self.output_data, "workspaces": self.workspace_data, "windows": self.window_data}[command])

    def action(self, action, **fields):
        self.actions.append((action, fields))
        if action == "window-focus":
            self.focus_id = fields["window"]
        elif action == "workspace-switch":
            workspace = next(entry for entry in self.workspace_data if entry["name"] == fields["workspace"])
            self.focus(workspace)
            self.after_focus()
        elif action in ("workspace-move-to-output", "consolidate-external"):
            raise AssertionError(action)

    def request(self, request):
        assert request["cmd"] == "workspace-placement" and request["version"] == 1
        op = request["op"]
        self.requests.append(op)
        state = dict(session=self.session, generation=self.generation,
                     projection={o["name"]: [o["modes"][0][k] for k in ("width", "height", "refresh_mhz")]
                                 for o in self.output_data if o["enabled"]},
                     bindings={w["name"]: [w["id"], w["output"]] for w in self.workspace_data
                               if w["name"] in adapter.NAMES})
        if self.pending:
            old, name, dest, token = self.pending
            if old["generation"] != self.generation or old["bindings"][name] != state["bindings"][name]:
                self.pending = None
        if op == "status":
            assert len(request) == 3
            return dict(version=1, state=state, ready=True, attempt=self.attempt, pending=bool(self.pending),
                        status="reserved" if self.pending else "applied" if self.attempt else "idle")
        if op == "reserve":
            assert len(request) == 6 and request["state"] == state and not self.pending
            self.attempt += 1
            token = f"once-{self.attempt}"
            self.pending = state, request["name"], request["destination"], token
            if self.fault == "reserve":
                raise TimeoutError
            return dict(version=1, attempt=self.attempt, token=token)
        assert op == "apply" and len(request) == 5
        if self.fault == "apply":
            raise TimeoutError
        if (not self.pending or request["session"] != self.session or request["token"] != token or old != state):
            raise adapter.InvalidState("stale")
        self.pending = None
        workspace = next(w for w in self.workspace_data if w["name"] == name)
        self.actions.append(("transfer", dict(workspace=name, output=workspace["output"], destination=dest)))
        workspace["output"] = dest
        self.after_move()
        if self.fault == "receipt":
            raise TimeoutError
        return dict(version=1, attempt=self.attempt, id=workspace["id"], destination=dest)

    def focus(self, workspace):
        for entry in self.workspace_data:
            entry["focused"] = entry["id"] == workspace["id"]
        for output in self.output_data:
            output["focused"] = output["name"] == workspace["output"]
            if output["focused"]:
                output["active_workspace"] = workspace["id"]

    def place(self, moves=None):
        (moves or adapter.WorkspaceMoves()).reconcile(self, adapter.placement_projection(self.output_data), "eDP-1")


class Clock:
    now = 0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class PlacementFixtures(unittest.TestCase):
    def test_rank_uses_enabled_active_pixel_area_and_connector_tie(self):
        laptop = display("eDP-1", 3840, 2400)
        smaller = display("DP-1", 2560, 1080, logical_size=[6000, 4000])
        smaller["modes"].append({"width": 7680, "height": 4320, "current": False})
        bigger = display("DP-2", 1920, 1600, logical_size=[960, 800])
        disabled = display("DP-0", 7680, 4320, enabled=False)
        for outputs, external, internal in (
            ([laptop], "eDP-1", "eDP-1"),
            ([laptop, smaller], "DP-1", "eDP-1"),
            ([disabled, laptop, bigger, smaller], "DP-2", "eDP-1"),
            ([display("DP-2", 1080, 2560), laptop, smaller], "DP-1", "eDP-1"),
            ([disabled, bigger, smaller], "DP-2", "DP-2"),
        ):
            with self.subTest(external=external, internal=internal, count=len(outputs)):
                targets = adapter.placement_targets(adapter.placement_projection(outputs), "eDP-1")
                self.assertEqual(targets, {name: external if name.startswith("ext-") else internal for name in adapter.NAMES})

    def test_block_on_missing_or_invalid_active_mode_or_no_enabled_outputs(self):
        for modes in (None, [], [{"current": False}], [{"current": True, "width": True, "height": 5}],
                      [{"current": True, "width": 0, "height": 5}], display("DP-1")["modes"] * 2):
            projection = adapter.placement_projection([display("eDP-1"), display("DP-1", modes=modes)])
            with self.assertRaisesRegex(adapter.InvalidState, "active mode"):
                adapter.placement_targets(projection, "eDP-1")
        with self.assertRaisesRegex(adapter.InvalidState, "no enabled"):
            adapter.placement_targets(adapter.placement_projection([display("DP-1", enabled=False)]), "eDP-1")

    def test_settle_preserves_edges_and_ignores_nonplacement_updates(self):
        laptop, external = display("eDP-1"), display("DP-1")
        before = adapter.placement_projection([laptop, external])
        settle = adapter.TopologySettle()
        settle.observe(before, 0)
        self.assertFalse(settle.ready(0.49))
        self.assertTrue(settle.ready(0.5))
        settle.due = None  # watcher consumed this occurrence
        cosmetic = dict(external, scale=2, powered=False, focused=True, active_workspace="ws:chat",
                        logical_size=[960, 540], usable_area=[960, 500])
        settle.observe(adapter.placement_projection([cosmetic, laptop]), 1)
        self.assertIsNone(settle.due)
        settle.observe(adapter.placement_projection([laptop]), 2)
        settle.observe(before, 2.25)
        self.assertFalse(settle.ready(2.74))
        self.assertTrue(settle.ready(2.75))
        replacement = adapter.placement_projection([laptop, dict(external, config_name="replacement")])
        settle.observe(replacement, 3)
        settle.observe(replacement, 3.25)  # duplicate does not extend quiet time
        self.assertTrue(settle.ready(3.5))
        self.assertNotEqual(before, replacement)
        self.assertNotEqual(before, adapter.placement_projection([laptop, display("DP-1", 2560, 1440)]))

    def test_subscription_frames_survive_timer_and_are_bounded(self):
        sender, receiver = adapter.socket.socketpair()
        with sender, receiver:
            receiver.setblocking(False)
            feed = adapter.EventFeed(receiver)
            sender.sendall(b'{"event":"outputs",')
            self.assertIsNone(feed.next_event(0))
            sender.sendall(b'"data":[]}\n{"event":"workspaces","data":[]}\n')
            self.assertEqual(feed.next_event(0), ("outputs", []))
            self.assertEqual(feed.next_event(0), ("workspaces", []))
            with mock.patch.object(adapter, "MAX_REPLY", 64):
                sender.sendall(b'x' * 64)
                with self.assertRaisesRegex(adapter.InvalidState, "oversized"):
                    feed.next_event(0)


class WatcherFixtures(unittest.TestCase):
    def setUp(self):
        self.clock = Clock()
        self.fake = Fake()
        self.log = mock.Mock()
        self.watcher = adapter.WorkspaceWatcher(self.fake, "eDP-1", self.clock, self.log)
        patch = mock.patch.object(adapter, "routing_lock", side_effect=lambda **_: contextlib.nullcontext())
        self.lock = patch.start()
        self.addCleanup(patch.stop)

    def outputs(self):
        self.watcher.observe("outputs", self.fake.query("outputs"))

    def advance(self, seconds):
        self.clock.sleep(seconds)
        self.watcher.tick()

    def test_duplicate_incident_requires_both_manual_repairs(self):
        f = self.fake
        original = f.workspace_data[-3:-1]
        copies = [dict(w, id="copy-"+w["id"]) for w in original]
        f.workspace_data.extend(copies)
        f.window_data = [dict(window(str(i)), workspace=original[int(i >= 4)]["id"]) for i in range(10)]
        roots = copy.deepcopy(f.window_data)
        self.outputs()
        self.advance(.5)
        f.window_data.append(dict(window("other"), workspace=copies[0]["id"]))
        self.advance(5)
        self.assertEqual(f.window_data[-1]["id"], "other")
        f.window_data.pop()
        for src, duplicate in zip(original, copies):
            src["output"] = "DP-2"
            self.advance(5)  # failed manual readback still has both copies
            self.assertFalse(f.requests)
            f.workspace_data.remove(duplicate)
            self.advance(5)
        self.assertEqual(f.window_data, roots)
        self.assertEqual([a[1]["workspace"] for a in f.actions], ["ext-code"])
        self.assertEqual(self.log.call_count, 2)
        self.assertFalse(self.watcher.blocked)

    def test_healthy_manual_transfer_waits_for_equal_final_edge_or_replacement(self):
        self.outputs()
        self.advance(0.5)
        self.assertEqual(len(self.fake.actions), 3)  # no focus restore
        self.fake.actions.clear()
        browser = next(entry for entry in self.fake.workspace_data if entry["name"] == "ext-browser")
        browser["output"] = "eDP-1"
        self.fake.focus(browser)
        self.fake.output_data[1].update(scale=2, powered=False)
        self.outputs()
        self.watcher.observe("workspaces", self.fake.query("workspaces"))
        self.advance(1)
        self.assertEqual(self.fake.actions, [])
        monitor = self.fake.output_data.pop()
        self.outputs()
        self.advance(0.25)
        self.fake.output_data.append(monitor)
        self.outputs()
        self.advance(0.25)
        self.assertEqual(self.fake.actions, [])
        self.advance(0.25)
        expected = [("transfer", {"workspace": "ext-browser", "output": "eDP-1", "destination": "DP-2"})]
        self.assertEqual(self.fake.actions, expected)
        self.fake.actions.clear()
        browser["output"] = "eDP-1"
        monitor["config_name"] = "replacement-with-same-mode"
        self.outputs()
        self.advance(0.5)
        self.assertEqual(self.fake.actions, expected)

    def test_fresh_output_mismatch_restarts_settle(self):
        self.outputs()
        self.fake.output_data[1]["config_name"] = "changed-without-an-event-yet"
        self.advance(0.5)
        self.assertEqual(self.fake.actions, [])
        self.lock.assert_not_called()
        self.advance(0.5)
        self.assertEqual(sum(action == "transfer" for action, _ in self.fake.actions), 3)

    def test_missing_during_disconnect_waits_and_recovers_without_restart(self):
        self.outputs()
        self.advance(0.5)
        self.fake.actions.clear()
        self.log.reset_mock()
        self.fake.output_data.pop()
        missing = self.fake.workspace_data.pop()
        # Temporarily evacuated workspaces can still be assigned to a different
        # enabled connector during a swap; no writes even with valid sources.
        self.fake.output_data.append(display("DP-7"))
        for workspace in self.fake.workspace_data:
            if workspace["output"] == "DP-2":
                workspace["output"] = "DP-7"
        self.outputs()
        self.advance(0.5)
        self.assertEqual(self.fake.actions, [])
        self.log.assert_called_once_with("placement waiting: missing or ambiguous named workspace: ext-code")
        self.advance(adapter.RETRY_SECONDS)
        self.log.assert_called_once()
        self.fake.workspace_data.append(dict(missing, output="eDP-1"))
        self.watcher.observe("workspaces", self.fake.query("workspaces"))
        self.advance(0.5)
        self.assertFalse(self.watcher.blocked)
        self.assertEqual(self.fake.actions[0], ("transfer", {"workspace": "ext-code", "output": "eDP-1", "destination": "DP-7"}))
        self.assertEqual(self.log.call_args_list[-1], mock.call("verified placement of all eight named workspaces"))

    def test_degraded_ipc_and_lock_contention_are_bounded(self):
        self.lock.side_effect = BlockingIOError
        self.outputs()
        self.advance(0.5)
        self.advance(1)
        self.lock.assert_called_once_with(nonblocking=True)
        self.log.assert_called_once_with("placement waiting: workspace routing lock is busy")
        self.lock.side_effect = lambda **_: contextlib.nullcontext()
        with mock.patch.object(self.fake, "query", side_effect=ValueError("must not enter journal")):
            self.advance(adapter.RETRY_SECONDS)
        self.log.assert_called_once()
        self.assertEqual(self.fake.actions, [])
        self.advance(adapter.RETRY_SECONDS)
        self.assertFalse(self.watcher.blocked)

    def test_feed_reconnect_without_changed_outputs_does_not_reapply(self):
        class Finished(Exception):
            pass

        output = ("outputs", self.fake.query("outputs"))
        self.outputs()
        self.advance(0.5)
        self.fake.workspace_data[-1]["output"] = "eDP-1"
        self.fake.actions.clear()
        waits = []
        stale = SimpleNamespace(buffer=b"", next_event=mock.Mock(side_effect=OSError))
        recovered = SimpleNamespace(buffer=b"", next_event=mock.Mock(side_effect=(output, None, Finished)))
        self.fake.subscribe = mock.Mock(side_effect=(contextlib.nullcontext(stale), OSError, contextlib.nullcontext(recovered)))
        with self.assertRaises(Finished):
            self.watcher.watch(waits.append)
        self.assertEqual(waits, [adapter.RETRY_SECONDS] * 2)
        self.assertEqual(self.fake.actions, [])
        self.assertEqual([call.args[0].split(":")[0] for call in self.log.call_args_list],
                         ["verified placement of all eight named workspaces",
                          "placement event feed unavailable; reconnecting", "placement event feed reconnected"])

    def test_lost_reply_rechecks_instead_of_repeating_or_undoing_move(self):
        self.fake.after_move = mock.Mock(side_effect=TimeoutError)
        self.outputs()
        self.advance(0.5)
        self.assertEqual([fields["workspace"] for _, fields in self.fake.actions], ["ext-term"])
        self.assertTrue(self.watcher.blocked)
        self.fake.after_move = lambda: None
        self.advance(adapter.RETRY_SECONDS)
        self.assertFalse(self.watcher.blocked)
        self.assertEqual([fields["workspace"] for action, fields in self.fake.actions if action == "transfer"],
                         ["ext-term", "ext-browser", "ext-code"])


class MoveFixtures(unittest.TestCase):
    def test_noop_and_invalid_preflight_have_no_writes(self):
        fake = Fake(("eDP-1",))
        fake.place()
        self.assertEqual(fake.actions, [])
        for break_snapshot in (
            lambda fake: fake.workspace_data.append(dict(fake.workspace_data[-1], id="duplicate-name")),
            lambda fake: fake.workspace_data[-1].update(output="unplugged"),
            lambda fake: fake.output_data[0].update(modes=[]),
        ):
            fake = Fake()
            break_snapshot(fake)
            with self.assertRaises(adapter.InvalidState):
                fake.place()
            self.assertEqual(fake.actions, [])

    def test_stale_batch_stops_after_first_observed_change(self):
        for transform in (
            lambda fake: fake.workspace_data.pop(),
            lambda fake: fake.workspace_data[-1].update(id="new-id"),
            lambda fake: fake.workspace_data[-1].update(output="DP-2"),
            lambda fake: fake.output_data[1].update(config_name="replacement"),
            lambda fake: fake.workspace_data[-3].update(output="eDP-1"),
        ):
            fake = Fake()
            first_move = fake.workspace_data[-3]
            fake.after_move = lambda: transform(fake)
            with self.assertRaises(adapter.InvalidState):
                fake.place()
            self.assertEqual(fake.actions, [("transfer", {"workspace": "ext-term", "output": "eDP-1", "destination": "DP-2"})])
            self.assertEqual(first_move["id"], "ws:ext-term")

    def test_restart_keeps_native_hold_and_rejects_late_apply(self):
        for fault in ("reserve", "apply", "receipt"):
            for edge in ("generation", "binding"):
                fake = Fake()
                fake.fault = fault
                with self.assertRaises((adapter.InvalidState, TimeoutError)):
                    fake.place()
                fake.fault = None
                stale = dict(cmd="workspace-placement", version=1, op="apply", session=fake.session, token="once-1")
                if fault != "receipt":
                    for _ in range(3):
                        with self.assertRaisesRegex(adapter.InvalidState, "pending"):
                            fake.place()
                    self.assertEqual(fake.requests.count("reserve"), 1)
                    self.assertEqual(fake.actions, [])
                    with self.assertRaises(adapter.InvalidState):
                        fake.request(stale | {"session": "other"})
                    if edge == "binding":
                        fake.workspace_data[-3]["id"] = "replacement"
                    else:
                        fake.generation += 1
                with self.assertRaises(adapter.InvalidState):
                    fake.request(stale)
                fake.place()
                self.assertEqual([a[1]["workspace"] for a in fake.actions], list(adapter.NAMES[-3:]))

    def test_detached_validation_and_name_only_route(self):
        f = Fake()
        parked = dict(f.workspace_data[-1], id="parked", name="other", output=None, index=None)
        f.workspace_data.append(parked)
        for change in (dict(index=1), dict(output="DP-2"), dict(active=True), dict(focused=True),
                       dict(name="ext-code"), dict(id="ws:chat")):
            f.workspace_data[-1] = parked | change
            with self.assertRaises(adapter.InvalidState):
                f.place()
        self.assertFalse(f.requests)
        f.workspace_data[-1] = parked
        adapter.route(f, "chat")
        self.assertEqual(f.actions, [("workspace-switch", {"workspace": "chat"})])
        f.place()

    def test_readback_drift_stops_until_fresh_pass(self):
        f = Fake()
        f.after_move = lambda: f.workspace_data[-1].update(output="DP-2")
        with self.assertRaises(adapter.InvalidState):
            f.place()
        f.place()
        self.assertEqual([a[1]["workspace"] for a in f.actions], ["ext-term", "ext-browser"])

    def test_wrong_protocol_or_malformed_token_never_applies(self):
        for op, change in (("status", {"version": 2}), ("status", {"pending": 0}),
                           ("reserve", {"token": ""}), ("reserve", {"attempt": True})):
            f = Fake()
            request = f.request
            f.request = lambda r: request(r) | (change if r["op"] == op else {})
            with self.assertRaises(adapter.InvalidState):
                f.place()
            self.assertNotIn("apply", f.requests)

    def test_native_moves_keep_ids_and_do_not_undo_observed_competing_focus(self):
        fake = Fake()
        unrelated = dict(fake.workspace_data[0], id="unrelated", name="unrelated", named=False)
        fake.workspace_data.append(unrelated)
        before = {entry["id"] for entry in fake.workspace_data}
        fake.after_move = lambda: fake.focus(unrelated)
        fake.place()
        self.assertEqual({entry["id"] for entry in fake.workspace_data}, before)
        self.assertTrue(unrelated["focused"])
        self.assertEqual(unrelated["output"], "eDP-1")
        self.assertEqual([action for action, _ in fake.actions], ["transfer"] * 3)


class IPCFixtures(unittest.TestCase):
    def test_transport_uses_typed_payload_and_rejects_bad_replies(self):
        payloads = (b'{"ok":null}\n', b'{"err":"stale"}\n', b'[]\n', b'{"ok":1}', b'invalid\n', b'x' * (adapter.MAX_REPLY + 1))
        for index, payload in enumerate(payloads):
            with self.subTest(index=index):
                connection = mock.MagicMock()
                connection.__enter__.return_value = connection
                connection.makefile.return_value = io.BytesIO(payload)
                with mock.patch.dict(adapter.os.environ, {"UMBRIEL_SOCKET": "/fixture/socket"}, clear=True):
                    ipc = adapter.IPC()
                with mock.patch.object(adapter.socket, "socket", return_value=connection):
                    if index == 0:
                        ipc.action("window-focus", window="opaque;$(not-shell)")
                    else:
                        with self.assertRaises((adapter.InvalidState, ValueError)):
                            ipc.action("window-focus", window="opaque;$(not-shell)")
                sent = connection.sendall.call_args.args[0]
                self.assertEqual(json.loads(sent), {"cmd": "action", "action": "window-focus", "window": "opaque;$(not-shell)"})
                connection.connect.assert_called_once_with("/fixture/socket")

    def test_startup_policy_does_not_depend_on_noctalia(self):
        fake = Fake()
        fake.place()
        fake.actions.clear()
        clock = Clock()
        sleep = mock.Mock(side_effect=clock.sleep)
        with mock.patch.object(adapter, "routing_lock", side_effect=lambda **_: contextlib.nullcontext()), \
                mock.patch.object(adapter.subprocess, "run", side_effect=AssertionError("shell must not be queried")) as run:
            adapter.startup(fake, "eDP-1", sleep, clock)
        run.assert_not_called()
        self.assertEqual(sleep.call_args_list, [mock.call(0.2)] * 3 + [mock.call(2)])
        self.assertFalse(any(action == "transfer" for action, _ in fake.actions))
        spawns = [fields["command"] for action, fields in fake.actions if action == "spawn"]
        self.assertEqual(spawns, ["discord", "signal-desktop", "Telegram", "viber", "ghostty"])
        self.assertNotIn(("workspace-switch", {"workspace": "main-browser"}), fake.actions)
        self.assertEqual(fake.actions[-2:], [("workspace-switch", {"workspace": "main-term"}),
                                            ("spawn", {"command": "ghostty"})])

    def test_startup_readiness_and_terminal_delay_are_outside_lock(self):
        fake = Fake()
        fake.place()
        fake.actions.clear()
        clock = Clock()
        held = False
        waits = []
        original_query, original_action = fake.query, fake.action
        first = True

        def query(command):
            nonlocal first
            if first:
                first = False
                self.assertFalse(held)
                raise OSError("compositor not ready")
            return original_query(command)

        def action(*args, **kwargs):
            self.assertTrue(held)
            return original_action(*args, **kwargs)

        @contextlib.contextmanager
        def lock(*, nonblocking):
            nonlocal held
            self.assertTrue(nonblocking)
            self.assertFalse(held, "startup must not acquire a nested routing lock")
            held = True
            try:
                yield
            finally:
                held = False

        def sleep(seconds):
            self.assertFalse(held)
            waits.append(seconds)
            clock.sleep(seconds)
            if seconds == 2:
                # A workspace transfer during the delay must be resolved afresh.
                fake.workspace_data[0]["output"] = "DP-2"

        fake.query, fake.action = query, action
        with mock.patch.object(adapter, "routing_lock", side_effect=lock):
            adapter.startup(fake, "eDP-1", sleep, clock)
        self.assertEqual(waits, [0.2] * 4 + [2])
        self.assertEqual(fake.actions[-2], ("workspace-switch", {"workspace": "main-term"}))
        self.assertFalse(held)

    def test_startup_readiness_failure_never_locks_or_launches(self):
        for disabled in (False, True):
            with self.subTest(disabled=disabled):
                failed = Fake()
                if disabled:
                    for output in failed.output_data:
                        output["enabled"] = False
                else:
                    failed.query = mock.Mock(side_effect=OSError("fixture unavailable"))
                with mock.patch.object(adapter, "routing_lock") as lock:
                    with self.assertRaisesRegex(adapter.InvalidState, "login app startup skipped"):
                        adapter.startup(failed, "eDP-1", lambda _: self.fail("slept after deadline"),
                                        mock.Mock(side_effect=(0, 21)))
                lock.assert_not_called()
                self.assertEqual(failed.actions, [])

    def test_degraded_login_skips_all_apps_without_notification(self):
        fake = Fake()
        fake.workspace_data.pop()
        clock = Clock()
        with mock.patch.object(adapter, "routing_lock", side_effect=lambda **_: contextlib.nullcontext()):
            with self.assertRaisesRegex(adapter.InvalidState, "login app startup skipped: .*ext-code"):
                adapter.startup(fake, "eDP-1", clock.sleep, clock)
        self.assertEqual(fake.actions, [])
        for command in ("startup", "watch"):
            with mock.patch.object(adapter.sys, "argv", ["adapter", command]), \
                    mock.patch.object(adapter, "IPC", side_effect=OSError), \
                    mock.patch.object(adapter, "journal") as journal, \
                    mock.patch.object(adapter.subprocess, "run") as run:
                self.assertEqual(adapter.main(), 1)
                journal.assert_called_once()
                run.assert_not_called()

    def test_topology_change_during_terminal_focus_skips_only_ghostty(self):
        fake = Fake(("eDP-1",))
        fake.after_focus = lambda: fake.output_data.append(display("DP-7"))
        clock = Clock()
        with mock.patch.object(adapter, "routing_lock", side_effect=lambda **_: contextlib.nullcontext()):
            with self.assertRaisesRegex(adapter.InvalidState, "outputs changed"):
                adapter.startup(fake, "eDP-1", clock.sleep, clock)
        self.assertEqual([fields["command"] for action, fields in fake.actions if action == "spawn"],
                         ["discord", "signal-desktop", "Telegram", "viber"])

    def test_startup_dispatch_has_no_outer_routing_lock(self):
        fake = Fake()
        with mock.patch.object(adapter.sys, "argv", ["adapter", "startup", "--primary", "fixture-output"]), \
                mock.patch.object(adapter, "IPC", return_value=fake), \
                mock.patch.object(adapter, "startup") as startup, \
                mock.patch.object(adapter, "routing_lock", side_effect=AssertionError("outer lock")):
            adapter.main()
        startup.assert_called_once_with(fake, "fixture-output")

    def test_assignment_preflights_all_names(self):
        fake = Fake()
        fake.workspace_data.pop()
        with self.assertRaisesRegex(adapter.InvalidState, "ext-code"):
            fake.place()
        self.assertEqual(fake.actions, [])

    def test_laptop_all_names_and_external_policy(self):
        for connectors, destination in ((("eDP-1",), "eDP-1"), (("eDP-1", "DP-2"), "DP-2"),
                                        (("eDP-1", "HDMI-A-1", "DP-2"), "DP-2"), (("DP-2",), "DP-2")):
            with self.subTest(connectors=connectors):
                fake = Fake(connectors)
                if "eDP-1" not in connectors:
                    for workspace in fake.workspace_data:
                        workspace["output"] = connectors[0]
                fake.place()
                self.assertEqual({entry["name"] for entry in fake.workspace_data}, set(adapter.NAMES))
                for entry in fake.workspace_data:
                    expected = destination if entry["name"].startswith("ext-") or "eDP-1" not in connectors else "eDP-1"
                    self.assertEqual(entry["output"], expected)

    def test_duplicate_or_missing_name_aborts_without_move(self):
        for missing in (False, True):
            fake = Fake()
            if missing:
                fake.workspace_data = fake.workspace_data[1:]
            else:
                extra = dict(fake.workspace_data[0], id="duplicate")
                fake.workspace_data.append(extra)
            with self.assertRaises(adapter.InvalidState):
                adapter.route(fake, "main-term", move=True)
            self.assertEqual(fake.actions, [])

    def test_current_output_not_id_prefix_used_for_routes(self):
        fake = Fake()
        fake.workspace_data[0]["output"] = "DP-2"
        adapter.route(fake, "main-term", move=True)
        self.assertEqual(fake.actions, [("column-move-to-workspace", {"workspace": "main-term"})])

    def test_smart_spawn_across_outputs_and_laptop_only(self):
        for connectors, external_focus, expected in ((("eDP-1",), False, "main-term"),
                                                     (("eDP-1", "DP-2"), False, "ext-term"),
                                                     (("eDP-1", "DP-2"), True, "main-term")):
            fake = Fake(connectors)
            fake.place()
            fake.actions.clear()
            if external_focus:
                for entry in fake.output_data:
                    entry["focused"] = entry["name"] == "DP-2"
            adapter.smart_spawn(fake, "terminal")
            self.assertEqual(fake.actions[0][1]["workspace"], expected)
            self.assertEqual(fake.actions[-1], ("spawn", {"command": "ghostty"}))

    def test_topology_change_after_focus_never_spawns(self):
        fake = Fake()
        fake.place()
        fake.actions.clear()
        fake.after_focus = lambda: fake.output_data.pop()
        with self.assertRaises(adapter.InvalidState):
            adapter.smart_spawn(fake, "browser", browser="zen-twilight")
        self.assertFalse(any(name == "spawn" for name, _ in fake.actions))

    def test_stale_active_id_suppresses_spawn(self):
        f = Fake()
        f.after_focus = lambda: f.output_data[0].update(active_workspace="replacement")
        with self.assertRaises(adapter.InvalidState):
            adapter.smart_spawn(f, "terminal")
        self.assertEqual(f.actions, [("workspace-switch", {"workspace": "ext-term"})])

    def test_browser_argv_is_quoted_not_evaluated(self):
        fake = Fake(("eDP-1",))
        command = 'zen-twilight "$(touch /not-executed)";echo not-a-command'
        adapter.smart_spawn(fake, "browser", browser=command)
        self.assertEqual(shlex.split(fake.actions[-1][1]["command"]), shlex.split(command))

    def test_selector_opaque_ids_duplicate_titles_and_controls(self):
        fake = Fake()
        fake.window_data = [window("id;$(not-a-command)"), window("second-id", title="same\n\t\u202ebidi\u2028line\u2029paragraph")]
        def choose(argv, **kwargs):
            self.assertEqual(argv[0], "rofi")
            self.assertIn("-no-custom", argv)
            self.assertNotIn("\u202e", kwargs["input"])
            self.assertEqual(len(kwargs["input"].splitlines()), 2)
            return SimpleNamespace(returncode=0, stdout="0\n")
        adapter.select_window(fake, "browser", choose)
        self.assertEqual(fake.actions, [("window-focus", {"window": "id;$(not-a-command)"})])

    def test_selector_cancel_custom_invalid_and_empty_never_act(self):
        for result in (SimpleNamespace(returncode=1, stdout="0\n"),
                       *(SimpleNamespace(returncode=0, stdout=text) for text in ("", "-1\n", "2\n", "01\n", "0;echo\n", "0\n1\n"))):
            fake = Fake()
            fake.window_data = [window("id")]
            adapter.select_window(fake, "browser", lambda *args, **kwargs: result)
            self.assertEqual(fake.actions, [])
        fake = Fake()
        adapter.select_window(fake, "ghostty", lambda *args, **kwargs: self.fail("picker ran without windows"))
        self.assertEqual(fake.actions, [])

    def test_selector_stale_or_changed_app_never_focuses(self):
        for remove in (True, False):
            fake = Fake()
            fake.window_data = [window("id")]
            def choose(*_args, **_kwargs):
                if remove:
                    fake.window_data.clear()
                else:
                    fake.window_data[0]["app_id"] = "unrelated"
                return SimpleNamespace(returncode=0, stdout="0\n")
            adapter.select_window(fake, "browser", choose)
            self.assertEqual(fake.actions, [])

    def test_bad_inventory_rejected(self):
        for data in ({}, [None], [window(1)], [window("id"), window("id")]):
            fake = Fake()
            fake.window_data = data
            with self.assertRaises(adapter.InvalidState):
                adapter.select_window(fake, "browser")
            self.assertEqual(fake.actions, [])

    def test_tab_order_and_edges(self):
        fake = Fake()
        fake.window_data = [window("d", 1, 1), window("a", 0, 0), window("c", 1, 0), window("b", 0, 1)]
        fake.focus_id = "b"
        adapter.traverse(fake, 1)
        self.assertEqual(fake.focus_id, "c")
        adapter.traverse(fake, -1)
        self.assertEqual(fake.focus_id, "b")
        fake.focus_id = "a"
        fake.actions.clear()
        adapter.traverse(fake, -1)
        self.assertEqual(fake.actions, [])
        fake.focus_id = "d"
        adapter.traverse(fake, 1)
        self.assertEqual(fake.actions, [])

    def test_bottom_expel_not_focused_row(self):
        fake = Fake()
        fake.window_data = [window("a", 0, 0), window("b", 0, 1), window("c", 0, 2)]
        fake.focus_id = "a"
        adapter.expel_bottom(fake)
        self.assertEqual(fake.actions, [("window-focus", {"window": "c"}), ("window-consume-or-expel-right", {})])

    def test_floating_and_ambiguous_order_refused(self):
        for ambiguous in (False, True):
            fake = Fake()
            fake.window_data = [window("a")]
            fake.focus_id = "a"
            if ambiguous:
                fake.window_data.append(window("b"))
            else:
                fake.window_data[0]["floating"] = True
            with self.assertRaises(adapter.InvalidState):
                adapter.traverse(fake, 1)
            self.assertEqual(fake.actions, [])

    def test_focus_changes_do_not_change_topology_signature(self):
        fake = Fake()
        before = adapter.topology(fake)
        for entry in fake.output_data:
            entry["focused"] = not entry["focused"]
        self.assertEqual(before, adapter.topology(fake))


if __name__ == "__main__":
    unittest.main(verbosity=2)
