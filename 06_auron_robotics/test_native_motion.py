"""Verify safe action selection and stop reporting with no physical motion."""

from unittest import TestCase
from unittest.mock import Mock, patch

from . import auron, native_motion as native
from .manual_motion import Odom
from .test_forward_motion import profile


class NativeMotionTests(TestCase):
    def goal(self, command, servers, limits):
        station = profile("classroom")
        robot = Mock()
        robot.service.return_value = {"values": [{"type": 3, "double_value": val} for val in limits]}
        plan = auron.motion_plan(station, command)
        with (
            patch.object(auron, "create_connection"),
            patch.object(auron, "call_service", return_value={"action_servers": servers}),
        ):
            return native.goal_for(station, plan, robot)

    def test_forward_uses_native_distance_speed_and_timeout(self):
        action, _, args = self.goal("forward", [native.DRIVE], [])
        self.assertEqual(action, native.DRIVE)
        self.assertEqual(args, {"target": {"x": 0.15, "y": 0.0, "z": 0.0},
                                "speed": 0.05, "time_allowance": {"sec": 6, "nanosec": 0}})

    def test_spin_requires_verified_speed_limit(self):
        for limits in ((0.4, 1.0), (0.15, 0.3), (), (0.15, float("nan"))):
            with self.subTest(limits=limits):
                self.assertIsNone(self.goal("left", [native.SPIN], limits))
        self.assertEqual(self.goal("left", [native.SPIN], (0.15, 0.20))[0], native.SPIN)

    def test_forward_verifies_distance_and_stop_without_clock_rpc(self):
        station = profile("classroom")
        plan = auron.motion_plan(station, "forward")
        goal = self.goal("forward", [native.DRIVE], [])
        robot = Mock()
        start = Odom(10, "odom", 0, 0, 0, 0, 0)
        settled = Odom(14, "odom", 0.15, 0, 0, 0, 0)
        with (
            patch.object(native, "watch", side_effect=[start, settled]) as watch,
        ):
            result = native.move(robot, station, plan, goal)
        self.assertTrue(result["stop_confirmed"])
        self.assertEqual(result["odometry_distance_m"], 0.15)
        self.assertTrue(watch.call_args.kwargs["settling"])
        robot.action.assert_called_once()

    def test_unknown_action_stop_is_never_retried(self):
        station = profile("classroom")
        plan = auron.motion_plan(station, "forward")
        goal = self.goal("forward", [native.DRIVE], [])
        robot = Mock()
        robot.action.side_effect = native.controls.UnknownStop("Termination unconfirmed.")
        odom = Odom(10, "odom", 0, 0, 0, 0, 0)
        with patch.object(native, "watch", return_value=odom):
            with self.assertRaisesRegex(native.controls.UnknownStop, "Termination unconfirmed"):
                native.move(robot, station, plan, goal)
        robot.action.assert_called_once()
