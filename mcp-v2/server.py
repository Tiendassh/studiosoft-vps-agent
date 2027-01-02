"""Local MCP diagnostic foundation; expose remotely only via authenticated gateway."""
import subprocess
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("StudioSoft MCP v2", host="127.0.0.1", port=8766)
SERVICES = ("studiosoft-queue-worker", "studiosoft-vps-agent", "gusty-ai-control", "sillytavern-cami-next", "ollama", "gusty-cami-memory")

@mcp.tool()
def service_status() -> dict:
    """Report systemd state of the fixed StudioSoft service allowlist."""
    result = {}
    for service in SERVICES:
        try:
            p = subprocess.run(["/usr/bin/systemctl", "is-active", service + ".service"], capture_output=True, text=True, timeout=5)
            result[service] = {"state": p.stdout.strip(), "exit_code": p.returncode}
        except (OSError, subprocess.TimeoutExpired):
            result[service] = {"state": "unavailable"}
    return result

if __name__ == "__main__":
    mcp.run(transport="streamable-http")
