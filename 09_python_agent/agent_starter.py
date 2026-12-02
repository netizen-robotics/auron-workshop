"""Fill in the tool selection step. The shared runner handles confirmation."""

from .agent import main


def select_tool(reply):
    """Return (tool_name, arguments) only when exactly one valid call exists."""
    calls = reply.get("tool_calls", [])
    if not isinstance(calls, list) or len(calls) != 1 or not isinstance(calls[0], dict):
        return None

    function = calls[0].get("function")
    if not isinstance(function, dict):
        return None

    name = function.get("name")
    arguments = function.get("arguments")
    if not isinstance(name, str) or not name or not isinstance(arguments, dict):
        return None
    return name, arguments


if __name__ == "__main__":
    main(select_tool)
