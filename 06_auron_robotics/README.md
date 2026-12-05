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

Run `python -m 06_auron_robotics.auron read NAME` for each fitted sensor listed in the [worksheet](sensor-worksheet.md). Compare the topic and unit for two sensors.

After the instructor verifies the assigned robot, manual mode, teleop path, motion limits, and independent stop, execute these **one at a time**. Read odometry before the first command and after each move.

```text
python -m 06_auron_robotics.auron move forward
python -m 06_auron_robotics.auron move left
python -m 06_auron_robotics.auron move stop
```

Enter `MOVE` only after checking the preview and the clear area with your spotter. Forward requests 15 cm and left requests a 90° turn. Compare the new odometry with the starting reading.

With Auron stationary, capture one RGB frame from its verified compressed color topic.

```text
python -m 06_auron_robotics.auron capture auron-rgb.jpg
```

Open the saved image and record its timestamp, dimensions, and one visible object. The capture command keeps existing files. Use a new filename for each later capture.
