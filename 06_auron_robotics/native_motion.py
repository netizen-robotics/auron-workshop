"""Send a bounded Nav2 motion goal through rosbridge when its limits fit."""

from contextlib import closing
from math import degrees, isfinite, radians, remainder, tau
from time import monotonic

from websocket import WebSocketException

from . import auron, manual_motion
from .clock_sync import seconds

controls = manual_motion.controls
DRIVE = "/drive_on_heading"
SPIN = "/spin"


def spin_within_limit(robot, limit):
    # Jazzy Spin reads behavior-server parameters and has no per-goal speed field.
    try:
        answer = robot.service("/behavior_server/get_parameters", "rcl_interfaces/srv/GetParameters",
                               {"names": ["min_rotational_vel", "max_rotational_vel"]}, monotonic() + 2)
        low, high = answer["values"]
        if low["type"] != 3 or high["type"] != 3:
            return False
        low, high = low["double_value"], high["double_value"]
        return isfinite(low) and isfinite(high) and 0 < low <= high <= limit
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, WebSocketException):
        # Unknown limits must never enable a faster native turn.
        return False


def goal_for(station, plan, robot):
    try:
        with closing(auron.create_connection(station["url"], timeout=3)) as socket:
            servers = auron.call_service(socket, "/rosapi/action_servers")["action_servers"]
    except (KeyError, TypeError, ValueError, RuntimeError, OSError, WebSocketException):
        return None  # Action discovery is read-only. Safe to choose teleop before dispatch.
    if plan["command"] == "forward" and DRIVE in servers:
        # The robot owns the distance limit, so allow time for the smoother to ramp up.
        allowance = plan["native_timeout_s"]
        return DRIVE, "nav2_msgs/action/DriveOnHeading", {
            "target": {"x": plan["stop_at_m"], "y": 0.0, "z": 0.0},
            "speed": plan["linear_x_m_s"], "time_allowance": {"sec": allowance, "nanosec": 0},
        }
    if plan.get("target_turn_deg") and SPIN in servers and spin_within_limit(robot, plan["angular_z_rad_s"]):
        return SPIN, "nav2_msgs/action/Spin", {
            "target_yaw": radians(plan["target_turn_deg"]),
            "time_allowance": {"sec": int(plan["seconds"]), "nanosec": 0},
        }
    return None


def watch(robot, odom_topic, mode, *, settling=False):
    deadline = monotonic() + 2.5
    last_stamp = {}
    ready = False
    first_stationary = None
    with robot.connect(deadline) as socket:
        for topic in (controls.STATUS, odom_topic):
            auron.send(socket, op="subscribe", topic=topic, queue_length=1,
                       qos={"durability": "volatile"})
        while True:
            event = controls.packet(socket, deadline, (lambda: False) if settling else robot.stopped,
                                    lambda p: p.get("op") == "publish" and p.get("topic") in (controls.STATUS, odom_topic))
            topic, message = event["topic"], event["msg"]
            try:
                stamp = seconds(message["stamp"] if topic == controls.STATUS else message["header"]["stamp"])
                previous = last_stamp.get(topic)
                if previous is not None and stamp <= previous:
                    continue
                last_stamp[topic] = stamp
                if topic == controls.STATUS:
                    state = tuple(message[key] for key in ("active_mode", "requested_mode", "state", "nav_ready"))
                    ready = state == (mode, mode, "idle", True) and previous is not None
                    if not settling and state != (mode, mode, "idle", True):
                        raise RuntimeError("Auron must be ready in Manual mode.")
                    continue
                odom = manual_motion.Odom.read(message, stamp)
            except (KeyError, TypeError, ValueError) as error:
                raise RuntimeError("Invalid robot telemetry.") from error
            if not odom.stopped():
                first_stationary = None
                if not settling:
                    raise RuntimeError("Auron must be stationary before motion.")
            elif first_stationary is None:
                first_stationary = stamp
            elif settling and stamp - first_stationary >= 0.25:
                return odom
            elif not settling and ready:
                return odom


def move(robot, station, plan, goal):
    action, action_type, request = goal
    odom_topic = station.get("sensors", {}).get("odometry", "/odom")
    origin = watch(robot, odom_topic, "manual")
    allowance = request["time_allowance"]["sec"]
    try:
        robot.action(action, action_type, request, monotonic() + allowance + 3)
    except (KeyboardInterrupt, OSError, ValueError, RuntimeError, WebSocketException) as error:
        try:
            watch(robot, odom_topic, "manual", settling=True)
        except (KeyboardInterrupt, OSError, ValueError, RuntimeError, WebSocketException):
            raise controls.UnknownStop(f"{error} Stop could not be confirmed. Use the independent stop.") from error
        if isinstance(error, controls.UnknownStop):
            raise
        raise RuntimeError(f"{str(error) or 'Operator interrupted the move.'} Stop confirmed by odometry.") from error
    try:
        settled = watch(robot, odom_topic, "manual", settling=True)
    except (OSError, ValueError, RuntimeError, WebSocketException) as error:
        raise controls.UnknownStop("Stop could not be confirmed. Use the independent stop.") from error
    distance, forward = settled.relative_to(origin)
    result = {"command_sent": plan["command"], "action": action, "stop_confirmed": True,
              "odometry_distance_m": round(distance, 3)}
    if action == DRIVE:
        if forward < plan["stop_at_m"] - 0.02:
            raise RuntimeError(f"Target distance was not verified by odometry ({forward:.3f} m). Stop confirmed.")
        if plan["forward_preset"] == "one_metre" and distance > plan["planned_distance_m"]:
            raise RuntimeError(f"Travel exceeded 1 m in odometry ({distance:.3f} m). Stop confirmed.")
        result["reason"] = "distance reached"
    else:
        angle = degrees(remainder(settled.yaw - origin.yaw, tau))
        if angle < plan["target_turn_deg"]:
            raise RuntimeError(f"Odometry measured {angle:.2f}° against the {plan['target_turn_deg']}° target. Stop confirmed.")
        result["odometry_turn_deg"] = round(angle, 2)
        result["reason"] = f"reached {plan['target_turn_deg']} degrees"
    return result
