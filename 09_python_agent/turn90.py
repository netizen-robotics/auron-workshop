"""Supervised verification of Auron's guarded velocity-only 90 degree turn."""
from importlib import import_module
import argparse
import asyncio
import json
from pathlib import Path
import sys
from typing import Literal

# MCP transports the reviewed goal to the instructor demo: https://github.com/modelcontextprotocol/python-sdk
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp import FastMCP

from .agent import TOOLS, select_tool
gemma = import_module("08_gemma_ollama.gemma")
mcp_read = import_module("07_ros_mcp.mcp_read")

auron = import_module("06_auron_robotics.auron")


def turn(station):
    result = auron.move(station, "left")
    return {**result, "command_sent": "turn90"}


def serve(station):
    server = FastMCP("Authorized Auron turn rehearsal")
    used = False

    @server.tool()
    def move_auron(command: Literal["left"]) -> dict:
        """Run the single operator-approved velocity-only left turn to 90 degrees."""
        nonlocal used
        if used or command != "left":
            raise ValueError("One approved left turn only.")
        used = True
        return turn(station)

    server.run(transport="stdio")


async def run(profile):
    proposal = select_tool(gemma.ask([{"role":"user","content":"Turn left"}], tools=TOOLS))
    if proposal != ("move_auron", {"command":"left"}):
        raise RuntimeError(f"Unexpected Gemma proposal: {proposal}")
    station = auron.load_station(profile)
    plan = auron.motion_plan(station,"left")
    print(json.dumps(plan, indent=2))
    if input("Full turn area clear and spotter ready with the independent stop? Enter TURN90: ") != "TURN90":
        return
    args = StdioServerParameters(command=sys.executable,
        args=["-m", f"{__package__}.turn90", str(Path(profile).resolve()), "--serve"],
        cwd=Path(__file__).resolve().parents[1])
    async with stdio_client(args) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            await mcp_read.call(session, "move_auron", {"command": "left"})


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("profile")
    p.add_argument("--serve",action="store_true")
    a = p.parse_args()
    if a.serve:
        serve(auron.load_station(a.profile))
    else:
        asyncio.run(run(a.profile))
