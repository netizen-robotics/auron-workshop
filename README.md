# Auron Workshop

Start with [Python Fundamentals](01_python_fundamentals/README.md). Topics 01–05 use your laptop and a simulated turtle. Topic 05 also has an optional robot reading. Topics 06–07 and 10–12 use Auron. Topic 08 uses laptop Ollama, and Topics 09 and 13 combine Ollama with Auron. Run commands from the checkout root in the VS Code Dev Container unless the lesson specifies the laptop.

## Get set up once

### Dev Container for Topics 01–13

1. Install [Git](https://git-scm.com/downloads). Install and start Docker Desktop (or Docker Engine on Linux). Run `docker version` in a host terminal and check for a **Server** section. [Docker setup](https://docs.docker.com/get-docker/)
2. Install VS Code, its **Dev Containers** extension, and OpenCode Desktop. [VS Code Dev Containers](https://code.visualstudio.com/docs/devcontainers/containers) · [OpenCode Desktop](https://opencode.ai/download)
3. Clone the repository. Open the cloned folder in VS Code and choose **Dev Containers: Reopen in Container**. Allow time for the first image download. The Dev Container pulls the versioned [runtime image](https://gallery.ecr.aws/netizen-robotics/auron-workshop) from Amazon ECR Public. Docker selects AMD64 or ARM64 automatically. Participants can pull it without an AWS account. The image includes the Python dependencies for Topics 06–13. If you already opened an older container, run **Dev Containers: Rebuild Container**.

   ```bash
   git clone https://github.com/netizen-robotics/auron-workshop.git
   cd auron-workshop
   ```

4. Open a **new VS Code terminal** after VS Code reconnects. Verify the runtime.

   ```bash
   echo "$ROS_DISTRO"
   python --version
   which python
   ```

   Expect `jazzy` and `/opt/auron-venv/bin/python`. Files you edit are saved in the cloned folder on your laptop.

### Station setup for Topics 06–13
Use the **VS Code Dev Container terminal** for the Python commands. Run the Ollama CLI and the robot dashboard on your laptop. The Python examples reach laptop Ollama at `http://host.docker.internal:11434`. On Linux Docker Engine, if that name is unavailable, add `"--add-host=host.docker.internal:host-gateway"` to the Dev Container's `runArgs`, configure Ollama to listen on an address reachable from Docker, and rebuild. See the [Ollama lesson](08_gemma_ollama/README.md) for the connectivity check.

Before your first robot exercise, copy the [example station profile](station.example.json) from the checkout root.

```sh
cp station.example.json station.json
```

Open `station.json` and replace `AURON_IP` with your robot’s hostname or LAN IP address. Keep the file for every robot lesson. Its only setting is `url`. For example:

```json
{"url": "ws://192.168.1.20:9090"}
```

Check the connection with `python -m 06_auron_robotics.auron topics`. Look for `/odom`. If a robot hostname fails inside Docker, use its LAN IP.

## Topics

| Topic | Folder |
| --- | --- |
| 01 · Python Fundamentals | [`01_python_fundamentals`](01_python_fundamentals/README.md) |
| 02 · Agentic Coding with OpenCode Desktop | [`02_agentic_coding`](02_agentic_coding/README.md) |
| 03 · ROS 2 Basic Concepts | [`03_ros2_basics`](03_ros2_basics/README.md) |
| 04 · Turtlesim Web Lab | [`04_turtlesim_web`](04_turtlesim_web/README.md) |
| 05 · Control Turtlesim with Python | [`05_turtlesim_python`](05_turtlesim_python/README.md) |
| 06 · Robot Control and Sensing | [`06_auron_robotics`](06_auron_robotics/README.md) |
| 07 · Connect Auron to ROS MCP | [`07_ros_mcp`](07_ros_mcp/README.md) |
| 08 · LLMs, Ollama and Gemma 4 | [`08_gemma_ollama`](08_gemma_ollama/README.md) |
| 09 · Build a Python Agent | [`09_python_agent`](09_python_agent/README.md) |
| 10 · Map and Navigate in the Dashboard | [`10_mapping_dashboard`](10_mapping_dashboard/README.md) |
| 11 · Switch Modes and Drive in SLAM | [`11_slam_teleop`](11_slam_teleop/README.md) |
| 12 · Program and Send a Nav2 Goal | [`12_navigation_goal`](12_navigation_goal/README.md) |
| 13 · Run Autonomous SLAM and Navigation Missions | [`13_autonomous_agents`](13_autonomous_agents/README.md) |

## Reference and troubleshooting

- The Dev Container supplies Python, ROS 2 Jazzy, turtlesim, rosbridge, Nav2, and SLAM Toolbox. Inspect the navigation and mapping interfaces with `ros2 interface show nav2_msgs/action/NavigateToPose` and `ros2 interface show slam_toolbox/srv/SaveMap`.
- Run `ros2 node list` and `ros2 topic list` to inspect the ROS graph while turtlesim runs. The local simulator needs ports 6080 and 9090 available on the laptop. If the browser loses its connection, check the startup terminal.
- Maintainers can rebuild the workshop image with `docker build -f .devcontainer/Workshop.Dockerfile -t auron-workshop:local .` from the repository root.
