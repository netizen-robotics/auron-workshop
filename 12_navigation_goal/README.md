# 12 · Program and Send a Nav2 Goal

[Workshop topic index](../README.md#topics)

Load the map saved in [Topic 11](../11_slam_teleop/README.md).

```sh
python -m 11_slam_teleop.starter mode nav
```

In the dashboard, use **Set initial pose** at Auron’s actual location and drag in its facing direction. If the dashboard needs the map selected, reopen the **same saved map** and then set the pose. Verify the displayed pose and heading. Use `status` below and wait for `active_mode` and `requested_mode` to be `nav`, `state` to be `idle`, and `nav_ready` to be `true`. Choose a nearby point in free space on this map. Read its X and Y in metres and heading in degrees.

```sh
python -m 11_slam_teleop.starter status
python -m 12_navigation_goal.starter --pose 0.6 0.0 0
```

Replace the example numbers with your chosen point. Review the goal before entering `RUN`. Watch the arrival and compare it with the printed action result. Ctrl+C requests cancellation. Use the independent stop if cancellation is unconfirmed.

For named goals, set A and B to clear points on your map in [checkpoints.py](checkpoints.py), then run `python -m 12_navigation_goal.starter A`. For a custom map, append `--map /share/auron/practice.yaml` to both the `mode nav` and goal commands.

**Optional coding exercise.** Implement the pose builder in [exercise.py](exercise.py). Try it offline by printing `build_pose(1, 2, 90)`. Compare its position and quaternion with the [working version](../11_slam_teleop/robot.py).

Continue to [Topic 13](../13_autonomous_agents/README.md).
