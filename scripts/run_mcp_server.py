from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app import mcp_server
from app.db import init_database


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run the MCP HTTP/SSE server.")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface for the MCP server.")
    parser.add_argument("--port", type=int, default=5000, help="Port for the MCP server.")
    parser.add_argument(
        "--reset-db",
        action="store_true",
        help="Initialize the SQLite database with fresh demo data before starting.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if args.reset_db:
        init_database(reset=True)
    mcp_server.run(host=args.host, port=args.port)


if __name__ == "__main__":
    main()

