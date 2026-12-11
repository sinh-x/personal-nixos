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
            "config_name": name + " monitor", "modes": [{"width": width, "height": height, "current": True}],
            **fields}


def window(identifier, column=0, row=0, app="zen", title="same"):
    return {"id": identifier, "app_id": app, "title": title, "workspace": "main:1",
            "column": column, "row": row, "floating": False}


class Fake:
    def __init__(self, connectors=("eDP-1", "DP-2")):
        self.output_data = [display(name) for name in connectors]
        self.workspace_data = [{"id": f"ws:{name}", "name": name, "named": True,
                                "index": index + 1, "output": "eDP-1", "focused": index == 0}
                               for index, name in enumerate(adapter.NAMES)]
        for output in self.output_data:
            output["active_workspace"] = self.workspace_data[0]["id"]
        self.window_data = []
        self.focus_id = None
        self.actions = []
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
            workspace = next(entry for entry in self.workspace_data if entry["name"] == fields["workspace"] and entry["output"] == fields["output"])
            self.focus(workspace)
            self.after_focus()
        elif action == "workspace-move-to-output":
            workspace = next(entry for entry in self.workspace_data if entry["name"] == fields["workspace"] and entry["output"] == fields["output"])
            workspace["output"] = fields["destination"]
            self.focus(workspace)
            self.after_move()

    def focus(self, workspace):
        for entry in self.workspace_data:
            entry["focused"] = entry["id"] == workspace["id"]
        for output in self.output_data:
            output["focused"] = output["name"] == workspace["output"]
            if output["focused"]:
                output["active_workspace"] = workspace["id"]

    def place(self, moves=None):
        (moves or adapter.WorkspaceMoves()).reconcile(self, adapter.placement_projection(self.output_data), "eDP-1")


GUARD = {"active": False, "previous": False, "transferred": False, "displaced": False, "declaration": True,
         "launch_reserved": False, "layout_override": False, "window_count": 0, "view_count": 0}


class NativeFake(Fake):
    """The NX-084 patched contract: guarded inventory plus a generation-checked retirement."""

    def __init__(self, connectors=("eDP-1", "DP-2")):
        super().__init__(connectors)
        for entry in self.workspace_data:
            entry.update(GUARD, active=entry["focused"])
        self.generation = 7
        self.retired = []
        self.before_retire = lambda: None
        self.after_retire = lambda: None
        self.guarded_calls = []

    def query(self, command):
        if command == "workspace-inventory":
            return {"generation": self.generation, "workspaces": copy.deepcopy(self.workspace_data)}
        return super().query(command)

    def action(self, action, **fields):
        super().action(action, **fields)
        self.generation += 1

    def guarded(self, command, args):
        self.guarded_calls.append((command, list(args)))
        assert command == "workspace-retire-redundant"
        self.before_retire()
        name, survivor_id, survivor_output, redundant_id, redundant_output, generation = args
        if generation != str(self.generation):
            return "refused", "stale inventory generation"
        retiring = next((entry for entry in self.workspace_data if entry["id"] == redundant_id), None)
        kept = next((entry for entry in self.workspace_data if entry["id"] == survivor_id), None)
        if (retiring is None or kept is None or retiring["output"] != redundant_output
                or kept["output"] != survivor_output or retiring["view_count"] or retiring["active"]):
            return "refused", "workspace identity not found"
        retiring.update(named=False, name="9", transferred=False)
        self.retired.append(redundant_id)
        self.generation += 1
        self.after_retire()
        return "ok", {"retired_id": redundant_id, "survivor_id": survivor_id, "survivor_output": survivor_output,
                      "generation": self.generation}

    def named_copies(self, name):
        return [entry for entry in self.workspace_data if entry["named"] and entry["name"] == name]


def collision(fake, name="ext-term", survivor_output="DP-2", **redundant):
    """Observed class: populated transferred owner on the external, inert laptop declaration of the same name."""
    survivor = next(entry for entry in fake.workspace_data if entry["name"] == name)
    survivor.update(output=survivor_output, transferred=True, declaration=False, window_count=2, view_count=2)
    extra = dict(survivor, id=f"ws:{name}:declared", output="eDP-1", index=9, focused=False, **GUARD)
    extra.update(redundant)
    fake.workspace_data.append(extra)
    return survivor, extra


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

    def test_healthy_manual_transfer_waits_for_equal_final_edge_or_replacement(self):
        self.outputs()
        self.advance(0.5)
        self.assertEqual(len(self.fake.actions), 4)  # three moves and one focus restore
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
        expected = [("workspace-move-to-output", {"workspace": "ext-browser", "output": "eDP-1", "destination": "DP-2"})]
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
        self.assertEqual(sum(action == "workspace-move-to-output" for action, _ in self.fake.actions), 3)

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
        self.assertEqual(self.fake.actions[0], ("workspace-move-to-output", {"workspace": "ext-code", "output": "eDP-1", "destination": "DP-7"}))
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
        self.assertEqual([fields["workspace"] for action, fields in self.fake.actions if action == "workspace-move-to-output"],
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
            self.assertEqual(fake.actions, [("workspace-move-to-output", {"workspace": "ext-term", "output": "eDP-1", "destination": "DP-2"})])
            self.assertEqual(first_move["id"], "ws:ext-term")

    def test_uncertain_native_move_never_replays_when_still_unconfirmed(self):
        fake = Fake()
        fake.action = mock.Mock(side_effect=TimeoutError)
        moves = adapter.WorkspaceMoves()
        with self.assertRaises(TimeoutError):
            fake.place(moves)
        with self.assertRaisesRegex(adapter.InvalidState, "refusing unchanged replay: ext-term"):
            fake.place(moves)
        fake.action.assert_called_once()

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
        self.assertEqual([action for action, _ in fake.actions], ["workspace-move-to-output"] * 3)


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
        self.assertFalse(any(action == "workspace-move-to-output" for action, _ in fake.actions))
        spawns = [fields["command"] for action, fields in fake.actions if action == "spawn"]
        self.assertEqual(spawns, ["discord", "signal-desktop", "Telegram", "viber", "ghostty"])
        self.assertNotIn(("workspace-switch", {"workspace": "main-browser", "output": "eDP-1"}), fake.actions)
        self.assertEqual(fake.actions[-2:], [("workspace-switch", {"workspace": "main-term", "output": "eDP-1"}),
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
        self.assertEqual(fake.actions[-2], ("workspace-switch", {"workspace": "main-term", "output": "DP-2"}))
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
        self.assertEqual(fake.actions, [("column-move-to-workspace", {"workspace": "main-term", "output": "DP-2"})])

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


class RecoveryFixtures(unittest.TestCase):
    def test_redundant_declaration_retired_then_normal_placement_keeps_survivor(self):
        fake = NativeFake()
        survivor, extra = collision(fake)
        kept = copy.deepcopy(survivor)
        log = mock.Mock()
        moves = adapter.WorkspaceMoves(log)
        fake.place(moves)
        self.assertEqual(fake.guarded_calls, [("workspace-retire-redundant",
                                               ["ext-term", "ws:ext-term", "DP-2", extra["id"], "eDP-1", "7"])])
        self.assertEqual(fake.retired, [extra["id"]])
        self.assertEqual(survivor, kept)  # identity, output and window state untouched
        moved = [fields["workspace"] for action, fields in fake.actions if action == "workspace-move-to-output"]
        self.assertEqual(moved, ["ext-browser", "ext-code"])
        for name in adapter.NAMES:
            copies = fake.named_copies(name)
            self.assertEqual(len(copies), 1, name)
            self.assertEqual(copies[0]["output"], "DP-2" if name.startswith("ext-") else "eDP-1")
        log.assert_called_once_with("retired redundant declaration: ext-term")
        # Re-running on the recovered, placed state is a no-op.
        fake.actions.clear()
        fake.place(moves)
        self.assertEqual(fake.actions, [])
        self.assertEqual(len(fake.guarded_calls), 1)

    def test_stock_compositor_blocks_like_before_without_any_write(self):
        fake = Fake()
        collision(fake)
        with self.assertRaisesRegex(adapter.InvalidState, "native recovery unavailable"):
            fake.place()
        self.assertEqual(fake.actions, [])

    def test_unproven_or_ambiguous_states_never_reach_the_compositor(self):
        def second_group(fake):
            collision(fake)
            collision(fake, "ext-code")

        def third_copy(fake):
            collision(fake)
            fake.workspace_data.append(dict(fake.workspace_data[-1], id="ws:third"))

        def missing(fake):
            collision(fake)
            fake.workspace_data[:] = [entry for entry in fake.workspace_data if entry["name"] != "chat"]

        def lookalike(fake):
            collision(fake, declaration=False)

        cases = {
            "both populated": lambda fake: collision(fake, view_count=1, window_count=1),
            "hidden view with zero windows": lambda fake: collision(fake, view_count=1),
            "active duplicate": lambda fake: collision(fake, active=True),
            "previous duplicate": lambda fake: collision(fake, previous=True),
            "layout override": lambda fake: collision(fake, layout_override=True),
            "launch reservation": lambda fake: collision(fake, launch_reserved=True),
            "displaced duplicate": lambda fake: collision(fake, displaced=True),
            "transferred duplicate": lambda fake: collision(fake, transferred=True),
            "untracked lookalike": lookalike,
            "survivor not transferred": lambda fake: (collision(fake)[0].update(transferred=False)),
            "survivor empty": lambda fake: (collision(fake)[0].update(view_count=0, window_count=0)),
            "survivor displaced": lambda fake: (collision(fake)[0].update(displaced=True)),
            "survivor off target": lambda fake: collision(fake, survivor_output="eDP-1"),
            "managed non-ext name": lambda fake: collision(fake, "main-term", survivor_output="DP-2"),
            "second duplicate group": second_group,
            "third copy": third_copy,
            "missing name": missing,
        }
        for label, build in cases.items():
            with self.subTest(case=label):
                fake = NativeFake()
                build(fake)
                before = copy.deepcopy(fake.workspace_data)
                with self.assertRaises(adapter.InvalidState):
                    fake.place()
                self.assertEqual(fake.guarded_calls, [])
                self.assertEqual(fake.actions, [])
                self.assertEqual(fake.workspace_data, before)

    def test_laptop_only_or_laptop_disabled_has_no_external_owner(self):
        for connectors in (("eDP-1",), ("DP-2",)):
            with self.subTest(connectors=connectors):
                fake = NativeFake(connectors)
                for entry in fake.workspace_data:
                    entry["output"] = connectors[0]
                collision(fake, survivor_output=connectors[0])
                fake.workspace_data[-1]["output"] = connectors[0]
                with self.assertRaises(adapter.InvalidState):
                    fake.place()
                self.assertEqual(fake.guarded_calls, [])
                self.assertEqual(fake.actions, [])

    def test_native_refusal_is_never_replayed_until_state_changes(self):
        fake = NativeFake()
        collision(fake)
        fake.before_retire = lambda: setattr(fake, "generation", fake.generation + 1)  # raced after our read
        moves = adapter.WorkspaceMoves()
        with self.assertRaisesRegex(adapter.InvalidState, r"refused \(stale inventory generation\): ext-term"):
            fake.place(moves)
        fake.before_retire = lambda: None
        fake.generation -= 1  # same native state as the refused request
        with self.assertRaisesRegex(adapter.InvalidState, "refusing unchanged replay: ext-term"):
            fake.place(moves)
        self.assertEqual(len(fake.guarded_calls), 1)
        fake.generation += 1  # a fresh qualifying state may proceed once
        fake.place(moves)
        self.assertEqual(len(fake.guarded_calls), 2)
        self.assertEqual(len(fake.retired), 1)

    def test_lost_reply_before_effect_is_not_replayed(self):
        fake = NativeFake()
        collision(fake)
        moves = adapter.WorkspaceMoves()
        fake.before_retire = mock.Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            fake.place(moves)
        with self.assertRaisesRegex(adapter.InvalidState, "refusing unchanged replay: ext-term"):
            fake.place(moves)
        self.assertEqual(len(fake.guarded_calls), 1)
        self.assertEqual(fake.retired, [])
        self.assertEqual(fake.actions, [])

    def test_lost_reply_after_effect_rereads_and_places_without_second_retirement(self):
        fake = NativeFake()
        survivor, _ = collision(fake)
        kept = copy.deepcopy(survivor)
        moves = adapter.WorkspaceMoves()
        fake.after_retire = mock.Mock(side_effect=TimeoutError)
        with self.assertRaises(TimeoutError):
            fake.place(moves)
        self.assertEqual(fake.actions, [])
        fake.after_retire = lambda: None
        fake.place(moves)
        self.assertEqual(len(fake.guarded_calls), 1)
        self.assertEqual(survivor, kept)
        self.assertEqual([fields["workspace"] for action, fields in fake.actions if action == "workspace-move-to-output"],
                         ["ext-browser", "ext-code"])

    def test_unconfirmed_reply_or_failed_readback_blocks_placement(self):
        def wrong_reply(fake):
            original = fake.guarded
            fake.guarded = lambda command, args: ("ok", dict(original(command, args)[1], survivor_id="other"))

        def survivor_changed(fake):
            fake.after_retire = lambda: fake.named_copies("ext-term")[0].update(view_count=1)

        def still_duplicated(fake):
            fake.after_retire = lambda: fake.workspace_data.append(dict(fake.workspace_data[-1], id="again",
                                                                        named=True, name="ext-term"))

        for transform, message in ((wrong_reply, "unconfirmed recovery reply: ext-term"),
                                   (survivor_changed, "recovery readback failed: ext-term"),
                                   (still_duplicated, "recovery readback failed: ext-term")):
            with self.subTest(case=transform.__name__):
                fake = NativeFake()
                collision(fake)
                transform(fake)
                with self.assertRaisesRegex(adapter.InvalidState, message):
                    fake.place()
                self.assertEqual(fake.actions, [])

    def test_untrusted_native_reason_is_not_journaled_verbatim(self):
        fake = NativeFake()
        collision(fake)
        fake.guarded = lambda command, args: ("refused", "Title: secret\nwindow")
        with self.assertRaisesRegex(adapter.InvalidState, r"refused \(unrecognized reason\): ext-term"):
            fake.place()

    def test_recovery_does_not_change_user_focus(self):
        fake = NativeFake()
        collision(fake)
        chat = next(entry for entry in fake.workspace_data if entry["name"] == "chat")
        fake.focus(chat)
        fake.place()
        self.assertTrue(chat["focused"])
        self.assertEqual(fake.retired, [fake.workspace_data[-1]["id"]])

    def test_watcher_reports_once_per_blocked_episode_then_recovers(self):
        clock, log = Clock(), mock.Mock()
        fake = NativeFake()
        collision(fake)
        fake.before_retire = mock.Mock(side_effect=TimeoutError)
        watcher = adapter.WorkspaceWatcher(fake, "eDP-1", clock, log)
        with mock.patch.object(adapter, "routing_lock", side_effect=lambda **_: contextlib.nullcontext()):
            watcher.observe("outputs", fake.query("outputs"))
            clock.sleep(0.5)
            watcher.tick()
            for _ in range(3):
                clock.sleep(adapter.RETRY_SECONDS)
                watcher.tick()
            self.assertEqual(len(fake.guarded_calls), 1)
            log.assert_called_once_with("placement waiting: placement IPC unavailable or malformed")
            fake.before_retire = lambda: None
            fake.generation += 1  # the compositor reports a changed workspace state
            clock.sleep(adapter.RETRY_SECONDS)
            watcher.tick()
        self.assertFalse(watcher.blocked)
        self.assertEqual([call.args[0] for call in log.call_args_list[1:]],
                         ["retired redundant declaration: ext-term", "verified placement of all eight named workspaces"])

    def test_guarded_transport_accepts_only_ok_or_typed_refusal(self):
        replies = {
            b'{"ok":{"retired_id":"a"}}\n': ("ok", {"retired_id": "a"}),
            b'{"err":"refused: stale inventory generation","generation":4}\n': ("refused", "stale inventory generation"),
        }
        bad = (b'{"err":"unknown command"}\n', b'{"err":"retirement applied but readback failed","generation":5}\n',
               b'{"err":"refused: x","generation":"5"}\n', b'{"ok":1,"generation":2}\n', b'[]\n')
        for payload in (*replies, *bad):
            with self.subTest(payload=payload):
                connection = mock.MagicMock()
                connection.__enter__.return_value = connection
                connection.makefile.return_value = io.BytesIO(payload)
                with mock.patch.dict(adapter.os.environ, {"UMBRIEL_SOCKET": "/fixture/socket"}, clear=True):
                    ipc = adapter.IPC()
                with mock.patch.object(adapter.socket, "socket", return_value=connection):
                    args = ["ext-term", "a", "DP-2", "b", "eDP-1", "4"]
                    if payload in replies:
                        self.assertEqual(ipc.guarded("workspace-retire-redundant", args), replies[payload])
                    else:
                        with self.assertRaises(adapter.InvalidState):
                            ipc.guarded("workspace-retire-redundant", args)
                self.assertEqual(json.loads(connection.sendall.call_args.args[0]),
                                 {"cmd": "workspace-retire-redundant", "args": args})

    def test_malformed_inventory_is_unavailable_not_guessed(self):
        for transform in (lambda inv: inv.pop("generation"), lambda inv: inv.update(generation=-1),
                          lambda inv: inv["workspaces"][0].pop("declaration"),
                          lambda inv: inv["workspaces"][0].update(view_count="0"),
                          lambda inv: inv["workspaces"][0].update(transferred=1)):
            with self.subTest():
                fake = NativeFake()
                collision(fake)
                original = fake.query

                def query(command, original=original, transform=transform):
                    value = original(command)
                    if command == "workspace-inventory":
                        transform(value)
                    return value
                fake.query = query
                with self.assertRaisesRegex(adapter.InvalidState, "native recovery unavailable"):
                    fake.place()
                self.assertEqual(fake.guarded_calls, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
