"""Switch Auron modes and drive from the terminal in Mapping mode."""

import argparse
import json
from time import monotonic

from .workshop import default_station, run

KEYS = {"w": "forward", "a": "left", "d": "right", "s": "stop"}


def build_switch(mode, map_path):
    """Return the two string fields for the SwitchRobotMode request."""
    return {"mode": mode, "map_path": map_path}


def teleop(robot):
    robot.require_enabled()
    robot.teleop_stamp(monotonic() + 5)
    print("w forward · a left · d right · s stop · q quit. Press Enter after each key.")
    while True:
        key = input("Drive> ").strip().lower()
        if key == "q":
            return robot.drive("stop", monotonic() + 5, operator_teleop=True)
        if key in KEYS:
            print(json.dumps(robot.drive(KEYS[key], monotonic() + 10, operator_teleop=True)))
        else:
            print("Choose w, a, d, s or q.")


def main(switch_builder=build_switch):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--station", default=default_station())
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    modes = commands.add_parser("mode")
    modes.add_argument("mode", choices=("mapping", "nav"))
    modes.add_argument("--map", help="Robot-side YAML path for Navigation")
    commands.add_parser("teleop")
    save = commands.add_parser("save-map")
    save.add_argument("name", nargs="?", default="map")
    args = parser.parse_args()

    def operate(robot):
        match args.command:
            case "status":
                return robot.status(monotonic() + 5)
            case "mode":
                return robot.mode(args.mode, switch_builder)
            case "teleop":
                return teleop(robot)
            case "save-map":
                return robot.save_map(args.name)

    approval = None
    if args.command == "mode":
        if args.mode == "mapping" and args.map:
            parser.error("--map applies to Navigation only")
        approval = (f"Load {args.map or '/share/auron/map.yaml'} for Navigation." if args.mode == "nav"
                    else "Start Mapping. Save any current map first.")
    elif args.command == "teleop":
        approval = "Start keyboard control. Check clearance and the independent stop."
    elif args.command == "save-map":
        approval = f"Save /share/auron/{args.name}.yaml. An existing map may be replaced."
    run(parser, args.station, operate, cooperative=args.command != "teleop",
        approval=approval, map_path=getattr(args, "map", None))


if __name__ == "__main__":
    main()
