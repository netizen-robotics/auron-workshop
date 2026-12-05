# 11 · Switch Modes and Drive in SLAM

[Workshop topic index](../README.md#topics)

Complete the [dashboard practice](../10_mapping_dashboard/README.md) first. Use the checkout root in the VS Code Dev Container terminal.

Use the [robot URL from setup](../README.md#station-setup-for-topics-0613). Check status first.

```sh
python -m 11_slam_teleop.starter status
```

Save any map you want to keep before starting a fresh Mapping session. Review each operation before entering `RUN`.

```sh
python -m 11_slam_teleop.starter mode mapping
python -m 11_slam_teleop.starter status
python -m 11_slam_teleop.starter teleop
```

Check that `active_mode` and `requested_mode` both say `mapping`, `state` is `idle`, and `nav_ready` is `true` before driving. The status field also reports motion readiness in Mapping mode.

| Key, then Enter | Auron command |
| --- | --- |
| `w` | Forward |
| `a` | Turn left |
| `d` | Turn right |
| `s` | Send zero velocity |
| `q` | Send zero velocity and leave the menu |

Each key requests one short movement. Watch the map change and verify the robot stops. Drive and turn until the map shows a continuous strip of free space wide enough for Auron from its current position to your intended goals. Grey cells are unexplored. Press `q`, then save:

```sh
python -m 11_slam_teleop.starter save-map
```

Look for `/share/auron/map.yaml` in the result. Use `save-map practice` to keep a separate map. Continue to [Navigation](../12_navigation_goal/README.md).
