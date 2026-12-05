"""ROS timestamp helpers for live status heartbeats."""

CLOCK_MARGIN_S = 0.010


def seconds(stamp):
    sec, nanosec = stamp["sec"], stamp["nanosec"]
    if type(sec) is not int or type(nanosec) is not int:
        raise ValueError("Invalid robot timestamp.")
    if sec < 0 or not 0 <= nanosec < 10**9 or (sec == 0 and nanosec == 0):
        raise ValueError("Invalid robot timestamp.")
    return sec + nanosec / 1e9


def stamp_at(robot_time):
    sec = int(robot_time)
    return {"sec": sec, "nanosec": int((robot_time - sec) * 10**9)}


def status_offset(stamp, received):
    # Transit time ages a command instead of dating it ahead of the robot.
    return stamp - received - CLOCK_MARGIN_S
