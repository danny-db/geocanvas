"""Run SQL on the GeoCanvas warehouse from the command line.

    .venv/bin/python scripts/sql.py "SELECT current_version()"
    .venv/bin/python scripts/sql.py -f setup/01_demo_data.sql

A file may hold several statements, each ending with a semicolon at the end of a line.
Profile and warehouse come from DATABRICKS_CONFIG_PROFILE (unset: the SDK's default auth) and
GEOCANVAS_WAREHOUSE_ID (required).
"""
import argparse
import json
import os
import re
import sys
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementState

PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE")  # unset: the SDK's default auth
WAREHOUSE_ID = os.getenv("GEOCANVAS_WAREHOUSE_ID") or sys.exit("export GEOCANVAS_WAREHOUSE_ID (the SQL warehouse id) first")


def run(w: WorkspaceClient, statement: str, max_rows: int = 20) -> dict:
    resp = w.statement_execution.execute_statement(
        statement=statement, warehouse_id=WAREHOUSE_ID, wait_timeout="30s",
        disposition=Disposition.INLINE, format=Format.JSON_ARRAY)
    while resp.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        resp = w.statement_execution.get_statement(resp.statement_id)
    if resp.status.state != StatementState.SUCCEEDED:
        return {"ok": False, "error": resp.status.error.message if resp.status.error else str(resp.status.state)}
    cols = [c.name for c in (resp.manifest.schema.columns or [])] if resp.manifest else []
    rows = (resp.result.data_array or []) if resp.result else []
    return {"ok": True, "columns": cols, "rows": rows[:max_rows], "total_rows": resp.manifest.total_row_count if resp.manifest else 0}


def split_statements(text: str) -> list[str]:
    parts = re.split(r";\s*$", text, flags=re.M)
    return [p.strip() for p in parts if p.strip() and not all(l.strip().startswith("--") for l in p.strip().splitlines())]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("statement", nargs="?")
    ap.add_argument("-f", "--file")
    ap.add_argument("--json", action="store_true", help="print one JSON object per statement")
    ap.add_argument("--max-rows", type=int, default=20)
    args = ap.parse_args()
    text = open(args.file).read() if args.file else args.statement
    if not text:
        ap.error("give a statement or -f FILE")
    w = WorkspaceClient(profile=PROFILE)
    failed = 0
    for stmt in split_statements(text):
        started = time.time()
        out = run(w, stmt, args.max_rows)
        out["seconds"] = round(time.time() - started, 2)
        first_line = stmt.splitlines()[0][:90]
        if args.json:
            print(json.dumps({"statement": first_line, **out}))
        elif out["ok"]:
            print(f"OK   {out['seconds']:>6}s  {first_line}")
            if out["columns"] and out["rows"]:
                print("     " + " | ".join(out["columns"]))
                for r in out["rows"]:
                    print("     " + " | ".join("" if v is None else str(v)[:60] for v in r))
        else:
            print(f"FAIL {out['seconds']:>6}s  {first_line}\n     {out['error'][:400]}")
        failed += not out["ok"]
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
