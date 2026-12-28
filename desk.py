"""Operator console for the local, fictional lost-property desk."""

import argparse
import json
import os
import sys
from pathlib import Path

from agent.reports import REPORT_STATES, Reports

root = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--update",
    nargs=2,
    metavar=("REFERENCE", "STATUS"),
    help="Change a report to pending, desk or closed",
)
args = parser.parse_args()
queue = Reports(
    os.getenv("DATABASE_URL") or os.environ.get("LOSTLINE_DB", root / "data" / "reports.sqlite3")
)
if args.update:
    code, state = args.update
    if state not in REPORT_STATES:
        parser.error("Unknown status")
    if not queue.update_status(code, state):
        sys.exit("Unknown reference")
    print("Updated", code, state)
else:
    for row in queue.recent()[0]:
        print(json.dumps(row, ensure_ascii=True))
