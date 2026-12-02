"""Command line: feed-check {run,sql}."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checks import check_all, load_config
from .sql import render_sql


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="feed-check", description="Freshness and completeness checks for data feeds.")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="check every feed in a config file")
    r.add_argument("config"); r.add_argument("--as-of", default=None, help="evaluation time (default: now, UTC)")
    r.add_argument("--state", default=None, help="JSON file that stores value hashes between runs (stuck-feed check)")
    r.add_argument("--json", action="store_true")
    s = sub.add_parser("sql", help="print the checks as SQL")
    s.add_argument("config"); s.add_argument("--dialect", choices=["postgres", "sqlserver"], default="postgres")
    args = p.parse_args(argv)

    feeds = load_config(args.config)
    if args.cmd == "sql":
        print("\n".join(render_sql(f, dialect=args.dialect) for f in feeds))
        return 0
    state = json.loads(Path(args.state).read_text()) if args.state and Path(args.state).exists() else {}
    results = check_all(feeds, args.as_of, state)
    if args.state:
        Path(args.state).write_text(json.dumps(state, indent=2))
    if args.json:
        print(json.dumps([x.to_dict() for x in results], indent=2))
    else:
        for x in results:
            print(f"[{x.status.upper():4}] {x.control_id} {x.subject}: {x.detail}"
                  + (f"  -> {x.failure_action}" if x.status != "pass" else ""))
    return 1 if any(x.status == "fail" for x in results) else 0


if __name__ == "__main__":
    sys.exit(main())
