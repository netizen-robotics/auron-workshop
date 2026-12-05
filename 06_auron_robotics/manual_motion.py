"""One approved manual move with robot-clock, mode, and odometry checks."""

from contextlib import ExitStack
from dataclasses import dataclass
from importlib import import_module
import json
from math import atan2, cos, degrees, hypot, isfinite, radians, remainder, sin, tau
from time import monotonic

from websocket import WebSocketException, WebSocketTimeoutException

from . import auron
from .clock_sync import seconds, stamp_at, status_offset

controls = import_module("11_slam_teleop.robot")

MAX_STATUS_AGE = 0.75
MAX_ODOM_AGE = 0.5
MIN_PROGRESS_M = 0.005
PROGRESS_WINDOW_S = 0.8
COMMAND_INTERVAL_S = 0.05
MIN_TURN_RAD = radians(0.5)


@dataclass(frozen=True)
class Odom:
    stamp: float
    frame: str
    x: float
    y: float
    yaw: float
    speed: float
    turn: float

    @classmethod
    def read(cls, message, stamp):
        pose = message["pose"]["pose"]
        twist = message["twist"]["twist"]
        x, y, z, w = (pose["orientation"][axis] for axis in "xyzw")
        yaw = atan2(2 * (w * z + x * y), 1 - 2 * (y * y + z * z))
        position = pose["position"]
        values = position["x"], position["y"], yaw, twist["linear"]["x"], twist["angular"]["z"]
        if not all(isfinite(value) for value in (*values, x, y, z, w)):
            raise ValueError("Odometry contains a nonfinite value.")
        return cls(stamp, message["header"]["frame_id"], *values)

    def stopped(self):
        return abs(self.speed) < 0.005 and abs(self.turn) < 0.02

    def relative_to(self, origin):
        if self.frame != origin.frame:
            raise RuntimeError("Odometry frame changed during the move.")
        dx, dy = self.x - origin.x, self.y - origin.y
        return hypot(dx, dy), dx * cos(origin.yaw) + dy * sin(origin.yaw)


class MotionSession:
    def __init__(self, socket, odom_socket, odom_topic, plan, robot, deadline):
        self.socket = socket
        self.odom_socket = odom_socket
        self.odom_topic = odom_topic
        self.plan = plan
        self.use_sim_time = False
        self.heartbeat_offset = None
        self.heartbeat_received = None
        self.robot = robot
        self.deadline = deadline
        self.status = None
        self.odom = None
        self.odom_received = None
        self.origin = None
        self.last_command_stamp = 0.0
        self.command_attempted = False
        self.zero_sent = False

    def age(self, stamp, now):
        return self.robot_time(now) - stamp

    def robot_time(self, now):
        if self.use_sim_time and self.status:
            # Use observed ROS stamps. Extrapolating by wall time can date
            # commands in the future on a slow simulator.
            return max(self.status[0], self.odom.stamp if self.odom else 0.0)
        return now + self.heartbeat_offset

    def subscribe(self):
        auron.send(self.socket, op="subscribe", topic=controls.STATUS, queue_length=1, qos={"durability": "volatile"})
        self.subscribe_odometry(self.odom_socket)

    def subscribe_odometry(self, socket):
        auron.send(socket, op="subscribe", topic=self.odom_topic, queue_length=1,
                   qos={"durability": "volatile", "reliability": "best_effort"})

    def read_telemetry(self, socket, deadline, wait):
        socket.settimeout(max(0.001, min(wait, deadline - monotonic())))
        try:
            packet = json.loads(socket.recv())
        except WebSocketTimeoutException:
            return False
        received = monotonic()
        op = packet.get("op")
        if op == "status" and packet.get("level") == "error":
            raise RuntimeError(packet.get("msg", "ROS bridge reported an error."))
        if op == "publish":
            try:
                self.accept_telemetry(packet, received)
            except (KeyError, TypeError, ValueError) as error:
                raise RuntimeError("Invalid robot telemetry.") from error
        return True

    def read_next(self, deadline):
        if self.read_telemetry(self.odom_socket, deadline, 0.02):
            # Consume packets already queued in the WebSocket before evaluating
            # the age of the latest sample. Keep the drain bounded.
            drain_deadline = min(deadline, monotonic() + 0.005)
            for _ in range(8):
                if monotonic() >= drain_deadline or not self.read_telemetry(self.odom_socket, drain_deadline, 0.001):
                    break
        self.read_telemetry(self.socket, deadline, 0.001)

    def accept_telemetry(self, packet, received):
        topic, message = packet.get("topic"), packet["msg"]
        if topic == controls.STATUS:
            stamp = seconds(message["stamp"])
            if self.status is not None and stamp <= self.status[0]:
                return
            if self.status is not None:
                # On physical robots preserve the tightest offset, so delayed
                # packets cannot make old odometry look fresh. Simulation
                # consumes ROS stamps directly in robot_time().
                offset = status_offset(stamp, received)
                self.heartbeat_offset = offset if self.heartbeat_offset is None else max(self.heartbeat_offset, offset)
                self.heartbeat_received = received
            self.status = stamp, tuple(message[key] for key in (
                "active_mode", "requested_mode", "state", "nav_ready"))
        elif topic == self.odom_topic:
            stamp = seconds(message["header"]["stamp"])
            if self.heartbeat_offset is None or self.age(stamp, received) >= MAX_ODOM_AGE:
                return
            if self.odom is None or stamp > self.odom.stamp:
                self.odom = Odom.read(message, stamp)
                self.odom_received = received

    def require_ready(self, now):
        if self.heartbeat_received is None or now - self.heartbeat_received >= MAX_STATUS_AGE:
            raise RuntimeError("Robot mode status went stale.")
        if self.status is None or self.age(self.status[0], now) >= MAX_STATUS_AGE:
            raise RuntimeError("Robot mode status went stale.")
        if self.status[1] != ("manual", "manual", "idle", True):
            raise RuntimeError("Auron must be ready in Manual mode.")
        if self.odom is None:
            raise RuntimeError("No fresh odometry received.")
        age = max(self.age(self.odom.stamp, now), now - self.odom_received)
        if age >= MAX_ODOM_AGE:
            raise RuntimeError(f"Odometry went stale (last sample {age * 1000:.0f} ms old).")

    def baseline(self, cutoff):
        # A sample generated after the phase started cannot come from the socket backlog.
        deadline = min(self.deadline, monotonic() + 1.5)
        while monotonic() < deadline:
            controls.remaining(self.deadline, self.robot.stopped)
            self.read_next(deadline)
            if (self.heartbeat_offset is not None and self.status and self.odom
                    and min(self.status[0], self.odom.stamp) > cutoff):
                self.require_ready(monotonic())
                if not self.odom.stopped():
                    raise RuntimeError("Auron must be stationary before motion.")
                return self.odom
        raise RuntimeError("No fresh mode and odometry samples before motion.")

    def send_velocity(self, linear, angular, now):
        moving = bool(linear or angular)
        raw_stamp = self.robot_time(now)
        if moving and raw_stamp <= self.last_command_stamp:
            # Never send duplicate or non-increasing nonzero timestamps.
            return
        self.socket.settimeout(COMMAND_INTERVAL_S)
        if moving:
            self.command_attempted = True
        auron.publish_twist(self.socket, self.plan["topic"], linear, angular, stamp_at(raw_stamp))
        self.last_command_stamp = raw_stamp

    def pulse(self):
        command = self.plan["command"]
        target_turn = self.plan.get("target_turn_deg")
        long_move = self.plan.get("forward_preset") == "one_metre" or target_turn is not None
        cutoff = max(self.robot_time(monotonic()), self.status[0], self.odom.stamp)
        origin = self.baseline(cutoff)
        self.origin = origin
        auron.send(self.socket, op="advertise", topic=self.plan["topic"], type=auron.VELOCITY_TYPE)
        start = monotonic()
        simulated_turn = self.use_sim_time and target_turn is not None
        # Wall watchdogs still stop a stalled publisher or paused simulator.
        wall_limit = self.plan["seconds"] * (4 if simulated_turn else 1)
        deadline = min(self.deadline, start + wall_limit)
        next_publish = progress_time = start
        progress = 0.0
        try:
            while True:
                now = monotonic()
                controls.remaining(self.deadline, self.robot.stopped)
                self.require_ready(now)
                distance, forward = self.odom.relative_to(origin)
                angle = remainder(self.odom.yaw - origin.yaw, tau)
                angular = self.plan["angular_z_rad_s"]
                if angular * angle < -abs(angular) * MIN_TURN_RAD:
                    raise RuntimeError("Odometry shows rotation in the wrong direction.")
                if command == "forward":
                    if forward < -MIN_PROGRESS_M:
                        raise RuntimeError("Odometry shows movement in the wrong direction.")
                    if distance >= self.plan["stop_at_m"]:
                        return origin, "distance reached"
                    if forward >= progress + MIN_PROGRESS_M:
                        progress, progress_time = forward, now
                    if now - progress_time >= PROGRESS_WINDOW_S:
                        raise RuntimeError("Forward progress stalled.")
                if target_turn is not None:
                    remaining_angle = radians(target_turn) - angle
                    if remaining_angle <= 0:
                        self.turn_before_stop = degrees(angle)
                        return origin, f"reached {target_turn} degrees"
                    if now - start >= 2 and angle < radians(2):
                        raise RuntimeError("Odometry shows insufficient left progress.")
                    angular = min(angular, max(0.10, remaining_angle * 1.4))
                if now >= deadline or (simulated_turn and self.odom.stamp - origin.stamp >= self.plan["seconds"]):
                    if long_move:
                        if target_turn is not None:
                            raise RuntimeError("90-degree turn reached its 14-second limit.")
                        raise RuntimeError("Forward run reached its 25-second limit before the target.")
                    return origin, "pulse complete"
                if now >= next_publish:
                    self.send_velocity(self.plan["linear_x_m_s"], angular, now)
                    next_publish = now + COMMAND_INTERVAL_S
                self.read_next(min(deadline, next_publish))
        finally:
            if self.command_attempted:
                try:
                    self.send_velocity(0.0, 0.0, monotonic())
                    self.zero_sent = True
                except (OSError, WebSocketException):
                    # AssistedTeleop still cancels and the robot watchdog remains active.
                    pass

    def confirm_stop(self):
        deadline = monotonic() + (5 if self.use_sim_time else 2)
        cutoff = max(self.odom.stamp, self.last_command_stamp, self.robot_time(monotonic()))
        with self.robot.connect(deadline) as socket:
            self.subscribe_odometry(socket)
            return self.settled_odometry(deadline, cutoff, socket)

    def settled_odometry(self, deadline, cutoff, socket):
        first_stationary = None
        last_stamp = None
        while monotonic() < deadline:
            self.read_telemetry(socket, deadline, 0.02)
            if self.odom is None:
                continue
            sample = self.odom
            latest_robot_time = self.robot_time(monotonic())
            if (sample.stamp <= cutoff or sample.stamp == last_stamp
                    or latest_robot_time - sample.stamp >= MAX_ODOM_AGE):
                continue
            last_stamp = sample.stamp
            if not sample.stopped():
                first_stationary = None
            elif first_stationary is None:
                first_stationary = sample.stamp
            elif sample.stamp - first_stationary >= 0.25:
                return sample
        raise controls.UnknownStop("Odometry did not confirm the stop. Use the independent stop.")


def move(station, plan):
    robot = controls.Robot(station)
    command = plan["command"]
    deadline = monotonic() + plan["seconds"] + 8
    with ExitStack() as sockets:
        socket = sockets.enter_context(robot.connect(min(deadline, monotonic() + 2)))
        odom_socket = sockets.enter_context(robot.connect(min(deadline, monotonic() + 2)))
        session = MotionSession(socket, odom_socket, station.get("sensors", {}).get("odometry", "/odom"),
                                plan, robot, deadline)
        try:
            response = robot.service("/robot_mode_manager/get_parameters", "rcl_interfaces/srv/GetParameters",
                                     {"names": ["use_sim_time"]}, min(deadline, monotonic() + 2))
            values = response.get("values")
            session.use_sim_time = (isinstance(values, list) and len(values) == 1
                                    and values[0].get("type") == 1 and values[0].get("bool_value") is True)
        except (OSError, RuntimeError, WebSocketException):
            # Older runtimes without parameter services use the physical clock policy.
            pass
        if session.use_sim_time and plan.get("target_turn_deg"):
            deadline = monotonic() + 4 * plan["seconds"] + 8
            session.deadline = deadline
        session.subscribe()
        session.baseline(0.0)
        try:
            allowance = 32 if plan.get("forward_preset") == "one_metre" else 25 if plan.get("target_turn_deg") else 10
            origin, reason = robot.assisted_teleop(min(deadline, monotonic() + 3), session.pulse, allowance_s=allowance)
        except (KeyboardInterrupt, OSError, ValueError, RuntimeError, WebSocketException) as error:
            if not session.command_attempted:
                raise
            try:
                stopped = session.confirm_stop()
            except (KeyboardInterrupt, OSError, ValueError, RuntimeError, WebSocketException):
                raise controls.UnknownStop(
                    f"{error} Stop could not be confirmed. Use the independent stop."
                ) from error
            if isinstance(error, controls.UnknownStop):
                raise
            message = str(error) or "Operator interrupted the move."
            distance, _ = stopped.relative_to(session.origin)
            if plan.get("target_turn_deg"):
                turn = degrees(remainder(stopped.yaw - session.origin.yaw, tau))
                observed = f"{turn:.2f}° of rotation"
            else:
                observed = f"{distance:.3f} m of travel"
            raise RuntimeError(f"{message} Stop confirmed by odometry after {observed}.") from error

        try:
            stopped = session.confirm_stop()
        except (KeyboardInterrupt, OSError, ValueError, RuntimeError, WebSocketException) as error:
            raise controls.UnknownStop("Stop could not be confirmed. Use the independent stop.") from error
        distance, forward = stopped.relative_to(origin)
        result = {"command_sent": command, "zero_sent": session.zero_sent, "stop_confirmed": True,
                  "odometry_distance_m": round(distance, 3), "reason": reason}
        if command == "forward":
            if forward < MIN_PROGRESS_M:
                raise RuntimeError("No forward movement was observed. Stop confirmed by odometry.")
            if plan.get("forward_preset") == "one_metre" and distance > plan["planned_distance_m"]:
                raise RuntimeError(f"Travel exceeded 1 m in odometry ({distance:.3f} m). Stop confirmed.")
            result["check"] = "Compare the odometry distance with the spotter's floor measurement."
        else:
            angle = remainder(stopped.yaw - origin.yaw, tau)
            direction = 1 if plan["angular_z_rad_s"] > 0 else -1
            measured = degrees(direction * angle)
            if measured < plan["target_turn_deg"]:
                raise RuntimeError(
                    f"Odometry measured {measured:.2f}° against the {plan['target_turn_deg']}° target. "
                    "Stop confirmed by odometry."
                )
            result["odometry_turn_deg"] = round(degrees(angle), 2)
            result["heading_change_before_stop_deg"] = session.turn_before_stop
        return result
