from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents import start_agents


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the A2A agent servers.")
    parser.add_argument("--mcp-url", default="http://127.0.0.1:5000/mcp", help="MCP endpoint the agents should use.")
    parser.add_argument("--data-port", type=int, default=10020, help="Port for the Data Agent service.")
    parser.add_argument("--support-port", type=int, default=10021, help="Port for the Support Agent service.")
    parser.add_argument("--router-port", type=int, default=10022, help="Port for the Router Agent service.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    start_agents(
        mcp_url=args.mcp_url,
        data_port=args.data_port,
        support_port=args.support_port,
        router_port=args.router_port,
    )
    print(
        f"Agents running on ports data={args.data_port}, support={args.support_port}, router={args.router_port}. "
        "Press Ctrl+C to stop."
    )
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("Stopping agent services.")


if __name__ == "__main__":
    main()


