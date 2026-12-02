# Auron Robotics

[Workshop topic index](../README.md#topics)

Work in pairs at your assigned physical Auron. One student operates the laptop and one watches the robot and the practice area. Switch roles after the direct ROS exercise. The instructor prepares Auron in manual mode with the supported assisted-teleop path ready and checks an independent stop.

See the [Dev Container station setup](../README.md#station-setup-for-topics-0613). Run the commands from the checkout root.

## 06 · Robot Control and Sensing

```text
python -m 06_auron_robotics.auron topics
python -m 06_auron_robotics.auron inventory
python -m 06_auron_robotics.auron read battery
python -m 06_auron_robotics.auron read odometry
```

Run `python -m 06_auron_robotics.auron read NAME` for each fitted sensor listed in the [worksheet](sensor-worksheet.md). Add any extra fitted streams from the topic list to `station.json` with the instructor. Record a field, its unit, and its reading. Note the topic type and frame where available.

On the rehearsal Auron, the base IMU was on `/imu/calibrated`. The camera published separate accelerometer and gyroscope streams. The wheel message reported position and left its velocity array empty. Use the reported battery voltage for the direct and MCP comparison.

After the instructor verifies the assigned robot, manual mode, teleop path, motion limits, and independent stop, execute these **one at a time**. Read odometry before the first command and after each move.

```text
python -m 06_auron_robotics.auron move forward
python -m 06_auron_robotics.auron move left
python -m 06_auron_robotics.auron move stop
```

Review the robot URL, topic, type, linear velocity in m/s, angular velocity in rad/s, and time limit. Enter `MOVE` only when the spotter confirms the area is clear. The left command targets 90° by odometry and stops at the target or after 14 seconds. Clear the full turning area and confirm the stop before continuing. The default forward preset previews 15 cm at 0.05 m/s. When the robot exposes DriveOnHeading, it executes that distance locally with a six-second timeout. The AssistedTeleop path uses a three-second pulse. A left turn uses native Spin only if the robot reports a turn-speed range within the approved workshop limit. For the one-metre demonstration, an instructor can set `motion.forward_preset` to `"one_metre"` in the assigned station profile after the station passes a supervised rehearsal. Mark the one-metre line and leave clear space beyond it. The helper begins stopping at 0.95 m of odometry displacement and caps the run at 25 seconds. Keep the spotter and independent stop ready. Compare the result with the floor measurement and verify the actual stop.

With Auron stationary, capture one RGB frame from its verified compressed color topic.

```text
python -m 06_auron_robotics.auron capture auron-rgb.jpg
```

Open the saved image and record its timestamp, dimensions, and one visible object. The capture command keeps existing files. Use a new filename for each later capture.
