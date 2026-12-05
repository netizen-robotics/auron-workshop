# 13 · Run Autonomous SLAM and Navigation Missions

[Workshop topic index](../README.md#topics)

Reuse the same profile from [Topic 11](../11_slam_teleop/README.md). Choose your free-space checkpoints as in [Topic 12](../12_navigation_goal/README.md).

Use the same Gemma model and single-tool selection from Wednesday. Open [mission.py](mission.py) and trace how the agent reads an observation through MCP, selects one tool, checks its result, and decides whether to continue. Change the mission wording and compare its choices. The spotter clears the bay before each run. Launch once and observe the run without approving individual steps.

### SLAM

After ending all navigation, start a fresh Mapping run. Leave dashboard **Auto mapping** off. Observe the map before starting the agent.

```sh
python -m 11_slam_teleop.starter mode mapping
python -m 11_slam_teleop.starter status
python -m 13_autonomous_agents.mapping "Map the nearby area. Move forward when clear and turn if needed."
```

Each mapping step uses the short corrections defined in Topic 11. In the log, find the LiDAR clearances, observed map cells, selected movement and odometry change. Find the mission’s completion reason. Compare the map with what you saw before the run and save it with `python -m 11_slam_teleop.starter save-map`.

### Navigation

Use the terminal lab’s saved map and its verified checkpoints. Switch to Navigation, set the initial pose, and confirm readiness as in [Topic 12](../12_navigation_goal/README.md).

```sh
python -m 13_autonomous_agents.navigation "Visit checkpoint A, then B, then finish."
```

Record the order Gemma selected, the result for each goal, and the arrivals you saw. Compare the requested route with the completed route. The mission uses the same [checkpoint table](../12_navigation_goal/checkpoints.py) as the direct goal command. When using a custom map, pass the same `--map` path to the navigation mission. An unavailable observation, invalid request, failed move or mission limit ends the run. If Ctrl+C cannot confirm cancellation, use the independent stop.
