"""Read and control one instructor-assigned Auron through rosbridge."""

import argparse
import base64
from contextlib import closing
from importlib import import_module
from io import BytesIO
import json
import math
from pathlib import Path
from time import monotonic, sleep
from urllib.parse import urlsplit

# Pillow decodes and saves RGB images: https://pillow.readthedocs.io/en/stable/reference/Image.html
# websocket-client connects to the ROS bridge: https://websocket-client.readthedocs.io/en/latest/
# rosbridge protocol: https://github.com/RobotWebTools/rosbridge_suite/blob/ros2/ROSBRIDGE_PROTOCOL.md
from PIL import Image
from websocket import create_connection, WebSocketException

clock_sync = import_module("06_auron_robotics.clock_sync")

VELOCITY_TYPE = "geometry_msgs/msg/TwistStamped"
MOTION_NAMES = ("forward", "left", "stop")


def load_station(path):
    overrides = json.loads(Path(path).read_text())
    if not isinstance(overrides, dict) or not isinstance(overrides.get("url"), str):
        raise ValueError("Set the instructor's rosbridge URL in station.json.")
    url = urlsplit(overrides["url"])
    if url.scheme not in ("ws", "wss") or not url.hostname or url.hostname == "auron_ip":
        raise ValueError("Set the instructor's rosbridge URL in station.json.")
    if url.username or url.password:
        raise ValueError("Use the instructor's URL without credentials in the file.")
    manual = json.loads(Path(__file__).with_name("station.example.json").read_text())
    thursday = Path(__file__).resolve().parents[1] / "11_slam_teleop" / "station.example.json"
    defaults = {**manual, **json.loads(thursday.read_text())}
    if overrides.keys() == {"url"}:
        defaults["enabled"] = True
        defaults["motion"]["enabled"] = True
    station = {**defaults, **overrides}
    for section in ("sensors", "motion", "mapping", "nav"):
        custom = overrides.get(section, {})
        if not isinstance(custom, dict):
            raise ValueError(f"Station setting {section} must be an object.")
        station[section] = {**defaults[section], **custom}
    nav_override = overrides.get("nav", {})
    if (station["nav"]["map_path"] != defaults["nav"]["map_path"]
            and "checkpoints" not in nav_override):
        station["nav"]["checkpoints"] = {}
    return station


def send(socket, **packet):
    socket.send(json.dumps(packet, allow_nan=False))


def receive(socket, matches):
    deadline = monotonic() + 5
    while monotonic() < deadline:
        socket.settimeout(max(0.01, deadline - monotonic()))
        packet = json.loads(socket.recv())
        if packet.get("op") == "status" and packet.get("level") == "error":
            raise RuntimeError(packet.get("msg", "ROS bridge reported an error."))
        if matches(packet):
            return packet
    raise TimeoutError("No matching response from Auron within five seconds.")


def call_service(socket, service):
    send(socket, op="call_service", service=service, id=service, args={})
    # Match this response to the request ID because one connection can see several packet types.
    result = receive(socket, lambda packet: packet.get("op") == "service_response"
                     and packet.get("id") == service)
    if not result.get("result"):
        raise RuntimeError(f"{service}: {result.get('values')}")
    return result["values"]


def topics(station):
    with closing(create_connection(station["url"], timeout=5)) as socket:
        response = call_service(socket, "/rosapi/topics")
    return dict(zip(response["topics"], response["types"], strict=True))


def subscribe_once(station, topic):
    with closing(create_connection(station["url"], timeout=5)) as socket:
        send(socket, op="subscribe", topic=topic, id="workshop-read", queue_length=1)
        return receive(socket, lambda packet: packet.get("op") == "publish"
                       and packet.get("topic") == topic)["msg"]


def summarize(message):
    fields = {}
    for key, value in message.items():
        if key == "data" or isinstance(value, list) and len(value) > 24:
            fields[key] = {"length": len(value), "sample": value[:5] if key != "data" else None}
            if key == "ranges":
                # Use only finite LiDAR ranges within the sensor’s advertised range in metres.
                valid = [item for item in value if isinstance(item, (int, float))
                         and math.isfinite(item) and message["range_min"] <= item <= message["range_max"]]
                fields[key]["nearest_valid_m"] = min(valid, default=None)
        else:
            fields[key] = value
    return fields


def read_sensor(station, name):
    topic = station["sensors"][name]
    return {"topic": topic, "fields": summarize(subscribe_once(station, topic))}


def capture_rgb(station, output):
    topic = station["sensors"]["rgb"]
    frame = subscribe_once(station, topic)
    if "format" not in frame:
        raise ValueError("Set rgb to Auron's verified sensor_msgs/msg/CompressedImage topic.")
    # rosbridge carries compressed image bytes as base64. Decode them before Pillow opens the frame.
    jpeg = BytesIO()
    with Image.open(BytesIO(base64.b64decode(frame["data"], validate=True))) as image:
        size = image.size
        image.convert("RGB").save(jpeg, "JPEG")
    with Path(output).open("xb") as file:
        file.write(jpeg.getbuffer())
    return {"topic": topic, "file": str(output), "size": size, "header": frame.get("header")}


def motion_plan(station, command):
    config = station["motion"]
    if config.get("enabled") is not True:
        raise RuntimeError("Motion remains disabled until the instructor verifies this station.")
    if config["topic"] != "/cmd_vel_teleop":
        raise ValueError("This starter supports Auron's /cmd_vel_teleop input.")
    linear = float(config["forward_m_s"])
    turn = float(config["turn_rad_s"])
    seconds = float(config["seconds"])
    if not (0 < linear <= 0.10 and 0 < turn <= 0.35 and 0 < seconds <= 0.60):
        raise ValueError("The station limits exceed the workshop pulse envelope.")
    x, z = {"forward": (linear, 0), "left": (0, turn), "stop": (0, 0)}[command]
    plan = {"command": command, "robot": station["url"], "topic": config["topic"],
            "type": VELOCITY_TYPE, "linear_x_m_s": x, "angular_z_rad_s": z, "seconds": seconds}
    if command == "forward":
        if linear != 0.05:
            raise ValueError("Both workshop forward presets require forward_m_s = 0.05.")
        preset = config.get("forward_preset", "classroom")
        if preset == "classroom":
            plan.update(forward_preset=preset, seconds=3.0, native_timeout_s=6, planned_distance_m=0.15, stop_at_m=0.15)
        elif preset == "one_metre":
            plan.update(forward_preset=preset, seconds=25.0, native_timeout_s=25, planned_distance_m=1.0, stop_at_m=0.95)
        else:
            raise ValueError("Choose classroom or one_metre for forward_preset.")
    elif command == "left":
        if turn < 0.15:
            raise ValueError("The 90-degree preset requires turn_rad_s of at least 0.15.")
        plan.update(target_turn_deg=90, seconds=14.0)
    return plan


def publish_twist(socket, topic, x, z, stamp):
    # Auron expects a stamped Twist: https://github.com/ros2/common_interfaces/blob/jazzy/geometry_msgs/msg/TwistStamped.msg
    send(socket, op="publish", topic=topic, msg={
        "header": {"frame_id": "base_link", "stamp": stamp},
        "twist": {"linear": {"x": x, "y": 0, "z": 0}, "angular": {"x": 0, "y": 0, "z": z}},
    })


def move(station, command):
    plan = motion_plan(station, command)
    if command != "stop":
        native = import_module("06_auron_robotics.native_motion")
        robot = native.controls.Robot(station)
        goal = native.goal_for(station, plan, robot)
        if goal is not None:
            return native.move(robot, station, plan, goal)
    topic = plan["topic"]
    if topics(station).get(topic) != VELOCITY_TYPE:
        raise RuntimeError("Expected TwistStamped on the supported velocity topic.")
    if command != "stop":
        return import_module("06_auron_robotics.manual_motion").move(station, plan)
    send_pulse(station, plan)
    return {"command_sent": command, "zero_sent": True, "check": "Verify motion and stop on Auron."}


def send_pulse(station, plan):
    topic = plan["topic"]
    with closing(create_connection(station["url"], timeout=2)) as socket:
        robot = import_module("11_slam_teleop.robot").Robot(station)
        stamp = robot.teleop_stamp(monotonic() + 2, require_mapping=False)
        send(socket, op="advertise", topic=topic, type=VELOCITY_TYPE)
        try:
            deadline = monotonic() + plan["seconds"]
            while monotonic() < deadline:
                publish_twist(socket, topic, plan["linear_x_m_s"], plan["angular_z_rad_s"], stamp())
                sleep(min(0.05, max(0, deadline - monotonic())))
        finally:
            publish_twist(socket, topic, 0, 0, stamp())


def confirmed(plan):
    print(json.dumps(plan, indent=2))
    if plan.get("target_turn_deg"):
        print("Confirm the full turning area is clear and the independent stop is ready.")
    if plan.get("forward_preset") == "one_metre":
        print("Confirm a marked lane with clear space beyond 1 m, a spotter, and the independent stop.")
    return input("Spotter ready and area clear? Enter MOVE to send this command: ") == "MOVE"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--station", default="station.json")
    sub = parser.add_subparsers(dest="exercise", required=True)
    sub.add_parser("topics")
    sub.add_parser("inventory")
    sub.add_parser("read").add_argument("sensor")
    sub.add_parser("capture").add_argument("output", type=Path)
    sub.add_parser("move").add_argument("command", choices=MOTION_NAMES)
    args = parser.parse_args()
    try:
        station = load_station(args.station)
        if args.exercise == "topics":
            result = topics(station)
        elif args.exercise == "inventory":
            active = topics(station)
            result = {name: {"topic": topic, "type": active.get(topic)}
                      for name, topic in station["sensors"].items()}
        elif args.exercise == "read":
            result = read_sensor(station, args.sensor)
        elif args.exercise == "capture":
            result = capture_rgb(station, args.output)
        else:
            result = move(station, args.command) if confirmed(motion_plan(station, args.command)) else {"cancelled": True}
        print(json.dumps(result, indent=2))
    except (OSError, EOFError, ValueError, KeyError, RuntimeError, WebSocketException) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
