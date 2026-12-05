"""Build and send one map-frame goal to a named Auron checkpoint."""

import argparse
from importlib import import_module
from .checkpoints import CHECKPOINTS
import math
from time import monotonic

workshop = import_module("11_slam_teleop.workshop")
workshop_robot = import_module("11_slam_teleop.robot")


def build_pose(x, y, yaw_deg):
    """Return a PoseStamped dictionary in the map frame."""
    # Position is in metres. Compute sin and cos of half the heading in radians.
    return workshop_robot.reference_pose(x, y, yaw_deg)


def main(pose_builder=build_pose):
    parser = argparse.ArgumentParser(description=__doc__)
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("checkpoint", nargs="?", choices=tuple(CHECKPOINTS))
    target.add_argument("--pose", nargs=3, type=float, metavar=("X", "Y", "YAW_DEG"))
    parser.add_argument("--map", help="Expected robot-side YAML path")
    parser.add_argument("--station", default=workshop.default_station())
    args = parser.parse_args()

    if args.pose and not all(math.isfinite(value) for value in args.pose):
        parser.error("Use finite numbers for --pose")
    name = args.checkpoint or "goal"
    point = dict(zip(("x", "y", "yaw_deg"), args.pose)) if args.pose else CHECKPOINTS[name]

    def navigate(robot):
        robot.station["nav"]["checkpoints"][name] = point
        return robot.navigate(name, pose_builder, monotonic() + 35)

    workshop.run(parser, args.station, navigate, map_path=args.map,
                 approval=f"Navigate to {point}. Verify this point is clear on the active map.")


if __name__ == "__main__":
    main()
