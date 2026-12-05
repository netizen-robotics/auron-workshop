"""Run either autonomous exercise using the common mission loop."""

import argparse
import asyncio
from importlib import import_module

from .mission import run_mission

workshop = import_module("11_slam_teleop.workshop")
controls = import_module("11_slam_teleop.robot")
gemma = import_module("08_gemma_ollama.gemma")


def main(mode, description):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("task")
    parser.add_argument("--station", default=workshop.default_station())
    parser.add_argument("--model", default=gemma.MODEL)
    if mode == "nav":
        parser.add_argument("--map", help="Expected robot-side YAML path")
    args = parser.parse_args()

    def start(robot):
        return asyncio.run(run_mission(robot, mode, args.task, controls.reference_pose, args.model))

    result = workshop.run(parser, args.station, start, map_path=getattr(args, "map", None),
                          approval=f"Start autonomous {mode}: {args.task}. Verify clearance and the independent stop.")
    if not result["steps"]:
        parser.exit(1, "Mission ended without a completed movement. Inspect the result.\n")
