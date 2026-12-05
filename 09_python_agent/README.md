# 09 · Build a Python Agent

[Workshop topic index](../README.md#topics)

Complete [Topic 07](../07_ros_mcp/README.md) and [Topic 08](../08_gemma_ollama/README.md). Run the commands from the repository root in the VS Code Dev Container terminal.

An agent asks a model to choose a tool. Start with a read-only question, then try an ambiguous request.

```sh
python -m 09_python_agent.agent "What is Auron's current battery reading?"
python -m 09_python_agent.agent "Go over there"
```

Compare the battery result with Topic 07. The second request should leave Auron stationary. To explore approval with a spotter present, run `python -m 09_python_agent.agent "Move forward"` and decline the prompt. Inspect the proposed distance.

For the coding exercise, implement `select_tool` in [agent_starter.py](agent_starter.py) and repeat the battery question using `09_python_agent.agent_starter`. Compare your function with [agent.py](agent.py).

With Auron stationary, capture a new frame and describe it.

```text
python -m 06_auron_robotics.auron capture auron-rgb-final.jpg
python -m 09_python_agent.describe_scene auron-rgb-final.jpg
```

Compare the description with the frame. Mark one correct object and location, and one claim you cannot verify. The vision script uses the image through local Ollama and has no ROS connection.
