"""Shared station setup and interruption handling for the Thursday labs."""

import json
from pathlib import Path
import signal
from threading import Event

from websocket import WebSocketException

from .robot import Robot, station_profile


def default_station():
    if not Path("station.json").exists() and Path("thursday.station.json").is_file():
        return "thursday.station.json"
    return "station.json"


def run(parser, station, operation, *, cooperative=True, approval=None, map_path=None):
    stopped = Event()
    previous_handler = signal.getsignal(signal.SIGINT)
    if cooperative:
        # Give a running Nav2 action time to cancel before closing its socket.
        signal.signal(signal.SIGINT, lambda *_: stopped.set())
    try:
        profile = station_profile(station, map_path)
        if approval:
            print(f"{profile['url']} — {approval}")
            if input("Enter RUN to continue: ").strip() != "RUN":
                parser.exit(1, "Cancelled.\n")
            profile["enabled"] = True
        robot = Robot(profile, stopped.is_set)
        result = operation(robot)
        print(json.dumps(result, indent=2))
        return result
    except (EOFError, KeyboardInterrupt, OSError, ValueError, KeyError, TypeError,
            RuntimeError, ExceptionGroup, WebSocketException) as error:
        parser.exit(1, f"Stopped: {describe_error(error)}\n")
    finally:
        signal.signal(signal.SIGINT, previous_handler)


def describe_error(error):
    if isinstance(error, ExceptionGroup):
        return "; ".join(describe_error(child) for child in error.exceptions)
    return str(error) or type(error).__name__
