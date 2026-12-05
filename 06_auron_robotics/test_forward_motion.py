"""Exercise the manual movement loop with a deterministic rosbridge and odometry."""

from contextlib import nullcontext
import json
from math import cos, sin
from unittest import TestCase
from unittest.mock import Mock, patch

from websocket import WebSocketConnectionClosedException, WebSocketTimeoutException

from . import auron, manual_motion as motion


class StationSocket:
    def __init__(self, fault=None):
        self.now = 10.0
        self.clock_rate = 1.0
        self.timeout = 0.025
        self.events = []
        self.odom_events = []
        self.streams = set()
        self.next_sample = self.now
        self.x = 0.0
        self.speed = 0.0
        self.angular = 0.0
        self.heading = 0.0
        self.started = None
        self.commands = []
        self.command_stamps = []
        self.cancelled = False
        self.allowance = None
        self.fault = fault

    def clock(self):
        return self.now

    def stamp(self):
        return motion.stamp_at(100 + self.clock_rate * self.now)

    def settimeout(self, timeout):
        self.timeout = timeout

    def advance(self, until):
        if self.fault != "stalled":
            scale = 0.5 if self.fault == "slow progress" else 1
            self.x += scale * self.speed * (until - self.now)
            self.heading += self.angular * self.clock_rate * (until - self.now)
        self.now = until

    def send(self, wire):
        message = json.loads(wire)
        op = message["op"]
        if message.get("service") == "/rosapi/get_time":
            raise AssertionError("Unexpected clock request")
        if op == "subscribe":
            self.streams.add(message["topic"])
        if op == "publish":
            self.speed = message["msg"]["twist"]["linear"]["x"]
            self.angular = message["msg"]["twist"]["angular"]["z"]
            self.commands.append((self.now, self.speed, self.angular))
            self.command_stamps.append(motion.seconds(message["msg"]["header"]["stamp"]))
            if (self.speed or self.angular) and self.started is None:
                self.started = self.now

    def sample(self, topic):
        stamp = self.stamp()
        if topic == "/odom":
            zero = {"x": 0.0, "y": 0.0, "z": 0.0}
            return {"header": {"stamp": stamp, "frame_id": "odom"},
                    "pose": {"pose": {"position": {**zero, "x": self.x},
                                      "orientation": {**zero, "z": sin(self.heading / 2),
                                                      "w": cos(self.heading / 2)}}},
                    "twist": {"twist": {"linear": {**zero, "x": self.speed},
                                        "angular": {**zero, "z": self.angular}}}}
        mode = "mapping" if self.started and self.fault == "mode" else "manual"
        return {"stamp": stamp, "active_mode": mode, "requested_mode": mode,
                "state": "idle", "nav_ready": True}

    def recv(self):
        return self.receive(self.events, self.timeout)

    def receive(self, events, timeout):
        if self.started and self.fault == "disconnected":
            raise WebSocketConnectionClosedException("Connection lost.")
        if self.started and self.fault == "interrupt":
            self.fault = None
            raise KeyboardInterrupt
        if self.streams and self.next_sample <= self.now:
            for topic in sorted(self.streams):
                if topic == "/odom" and self.started and self.fault == "stale odometry":
                    continue
                if topic == "/robot_mode_status" and self.started and self.fault == "stale status":
                    continue
                target = self.odom_events if topic == "/odom" else self.events
                target.append((self.now, {"op": "publish", "topic": topic, "msg": self.sample(topic)}))
            self.next_sample = self.now + 0.1
        deadline = self.now + timeout
        events.sort(key=lambda event: event[0])
        if events and events[0][0] <= deadline:
            when, message = events.pop(0)
            self.advance(max(self.now, when))
            return json.dumps(message)
        self.advance(deadline)
        raise WebSocketTimeoutException

    def odom_connection(self):
        socket = Mock()
        socket.send.side_effect = self.send
        socket.recv.side_effect = lambda: self.receive(self.odom_events, socket.settimeout.call_args.args[0])
        return socket

    def assisted(self, deadline, pulse, *, allowance_s):
        self.allowance = allowance_s
        if self.fault == "rejected":
            raise RuntimeError("AssistedTeleop rejected the goal.")
        try:
            return pulse()
        finally:
            self.cancelled = True


def profile(preset):
    return {"url": "ws://test-station:9090", "sensors": {"odometry": "/odom"},
            "motion": {"enabled": True, "topic": "/cmd_vel_teleop", "forward_m_s": 0.05,
                       "forward_preset": preset, "turn_rad_s": 0.2, "seconds": 0.4}}


class ForwardMotionTests(TestCase):
    def run_move(self, socket, preset="classroom", turn=None, use_sim_time=False):
        station = profile(preset)
        plan = auron.motion_plan(station, "left" if turn else "forward")
        robot = Mock()
        robot.service.return_value = {"values": [{"type": 1, "bool_value": use_sim_time}]}
        robot.stopped.return_value = False
        connections = [socket, socket.odom_connection(), socket.odom_connection()]
        robot.connect.side_effect = [nullcontext(connection) for connection in connections]
        robot.assisted_teleop.side_effect = socket.assisted
        with (
            patch.object(motion, "monotonic", socket.clock),
            patch.object(motion.controls, "monotonic", socket.clock),
            patch.object(motion.controls, "Robot", return_value=robot),
        ):
            return motion.move(station, plan)

    def test_odometry_drains_queued_samples_and_ignores_old_stamps(self):
        velocity, odom, robot = Mock(), Mock(), Mock()
        velocity.recv.side_effect = WebSocketTimeoutException
        frames = StationSocket()

        def event(stamp, position):
            packet = frames.sample("/odom")
            packet["header"]["stamp"] = motion.stamp_at(stamp)
            packet["pose"]["pose"]["position"]["x"] = position
            return json.dumps({"op": "publish", "topic": "/odom", "msg": packet})

        odom.recv.side_effect = [
            event(109.2, 1.0), event(109.95, 2.0), event(109.85, 3.0), WebSocketTimeoutException,
        ]
        plan = auron.motion_plan(profile("classroom"), "left")
        with patch.object(motion, "monotonic", return_value=10.0):
            session = motion.MotionSession(velocity, odom, "/odom", plan, robot, 20.0)
            session.heartbeat_offset = 100.0
            session.subscribe()
            session.read_next(10.1)
        self.assertEqual(session.odom.x, 2.0)
        subscription = json.loads(odom.send.call_args.args[0])
        self.assertEqual(subscription["queue_length"], 1)
        self.assertEqual(subscription["qos"]["reliability"], "best_effort")

    def test_first_fractional_ros_second_is_valid(self):
        self.assertAlmostEqual(motion.seconds({"sec": 0, "nanosec": 400_000_000}), 0.4)
        with self.assertRaises(ValueError):
            motion.seconds({"sec": 0, "nanosec": 0})

    def test_turn_with_slow_advancing_robot_clock(self):
        socket = StationSocket()
        socket.clock_rate = 0.4
        result = self.run_move(socket, turn="left", use_sim_time=True)
        self.assertGreater(socket.now - socket.started, 14.0)
        self.assertTrue(result["stop_confirmed"])
        self.assertGreaterEqual(result["odometry_turn_deg"], 90)

    def test_left_turn_reaches_ninety_without_clock_requests(self):
        socket = StationSocket()
        result = self.run_move(socket, turn="left")
        self.assertTrue(result["stop_confirmed"])
        self.assertGreaterEqual(result["odometry_turn_deg"], 90)
        for now, stamp in zip((command[0] for command in socket.commands), socket.command_stamps):
            self.assertLess(stamp, now + 100)
        self.assertEqual(socket.command_stamps, sorted(set(socket.command_stamps)))
        self.assertLessEqual(socket.commands[-1][0] - socket.started, 14)
        self.assertEqual(socket.commands[-1][1:], (0.0, 0.0))

    def test_left_turn_stops_on_telemetry_loss_or_interruption(self):
        for fault, message in (("stale status", "mode status went stale.*Stop confirmed"),
                               ("mode", "ready in Manual.*Stop confirmed"),
                               ("interrupt", "interrupted.*Stop confirmed"),
                               ("stale odometry", "Odometry went stale.*Use the independent stop"),
                               ("disconnected", "Connection lost.*Use the independent stop")):
            with self.subTest(fault=fault):
                socket = StationSocket(fault)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.run_move(socket, turn="left")
                self.assertTrue(socket.cancelled)
                self.assertEqual(socket.commands[-1][1:], (0.0, 0.0))

    def test_presets_stop_and_confirm_actual_travel(self):
        for preset, low, high, limit in (("classroom", 0.13, 0.16, 3.001), ("one_metre", 0.95, 1.0, 25.0)):
            with self.subTest(preset=preset):
                socket = StationSocket()
                result = self.run_move(socket, preset)
                self.assertGreaterEqual(result["odometry_distance_m"], low)
                self.assertLessEqual(result["odometry_distance_m"], high)
                self.assertLessEqual(socket.commands[-1][0] - socket.started, limit)
                self.assertTrue(result["zero_sent"])
                self.assertTrue(result["stop_confirmed"])
                self.assertTrue(socket.cancelled)
                self.assertEqual(socket.commands[-1][1], 0.0)
                self.assertGreater(socket.allowance, limit)

    def test_stall_mode_change_heartbeat_loss_and_interrupt_stop(self):
        for fault, message in (("stalled", "progress stalled"), ("mode", "ready in Manual"),
                               ("interrupt", "interrupted"),
                               ("stale status", "mode status went stale")):
            with self.subTest(fault=fault):
                socket = StationSocket(fault)
                with self.assertRaisesRegex(RuntimeError, message):
                    self.run_move(socket, "one_metre")
                self.assertTrue(socket.cancelled)
                self.assertEqual(socket.commands[-1][1], 0.0)
                self.assertLess(socket.commands[-1][0] - socket.started, 3.0)

    def test_long_run_is_bounded_even_with_continuous_progress(self):
        socket = StationSocket("slow progress")
        with self.assertRaisesRegex(RuntimeError, "25-second limit.*Stop confirmed"):
            self.run_move(socket, "one_metre")
        self.assertTrue(socket.cancelled)
        self.assertEqual(socket.commands[-1][1], 0.0)
        self.assertLessEqual(socket.commands[-1][0] - socket.started, 25.002)

    def test_rejected_action_publishes_no_velocity(self):
        socket = StationSocket("rejected")
        with self.assertRaisesRegex(RuntimeError, "rejected"):
            self.run_move(socket)
        self.assertFalse(socket.commands)

    def test_disconnect_and_stale_odometry_report_unconfirmed_stop(self):
        for fault in ("disconnected", "stale odometry"):
            with self.subTest(fault=fault):
                socket = StationSocket(fault)
                with self.assertRaisesRegex(motion.controls.UnknownStop, "Use the independent stop"):
                    self.run_move(socket, "one_metre")
                self.assertTrue(socket.cancelled)
                self.assertIsNotNone(socket.started)
                if fault == "stale odometry":
                    self.assertEqual(socket.commands[-1][1], 0.0)
