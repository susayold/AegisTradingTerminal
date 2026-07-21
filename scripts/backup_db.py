from __future__ import annotations

import sqlite3
import sys
from pathlib import Path


def main() -> int:
    source = Path(sys.argv[1]).resolve()
    destination = Path(sys.argv[2]).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    if not source.exists():
        raise SystemExit(f"Database does not exist: {source}")
    with sqlite3.connect(source) as source_db, sqlite3.connect(destination) as destination_db:
        source_db.backup(destination_db)
    print(destination)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

