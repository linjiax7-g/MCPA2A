from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.db import init_database  # noqa: E402


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Initialize the customer service SQLite database.")
    parser.add_argument("--reset", action="store_true", help="Drop the existing database before seeding data.")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    path = init_database(reset=args.reset)
    print(f"Database ready at {path}")


if __name__ == "__main__":
    main()



