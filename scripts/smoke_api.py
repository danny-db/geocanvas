"""Exercise the GeoCanvas API end to end: catalog, compile, preview, counts, save and load.

    .venv/bin/python scripts/smoke_api.py http://localhost:8765
    .venv/bin/python scripts/smoke_api.py https://geocanvas-<id>.aws.databricksapps.com --token-profile <profile>

Prints one line per check and exits 1 on any failure. Against a deployed app it sends a
bearer token from the given CLI profile; the Apps proxy forwards the user's identity.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import uuid

import httpx

def smoke_workflow(schema: str) -> dict:
    """A small workflow on the demo layers, which live in the app's write schema."""
    return {
        "id": str(uuid.uuid4()),
        "name": "Smoke: fatal crashes near Melbourne localities",
        "nodes": {
            "crashes": {"kind": "read_table", "params": {"table": f"{schema}.vic_road_crashes", "filter": "lga_name = 'MELBOURNE'"}},
            "fatal": {"kind": "buffer", "params": {"distance": "30 m"}},
            "places": {"kind": "read_table", "params": {"table": f"{schema}.melbourne_localities"}},
        },
        "edges": [{"from": "crashes.out", "to": "fatal.in"}],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("--token-profile")
    args = ap.parse_args()
    headers = {}
    if args.token_profile:
        tok = json.loads(subprocess.check_output(["databricks", "auth", "token", "-p", args.token_profile]))["access_token"]
        headers["Authorization"] = f"Bearer {tok}"
    c = httpx.Client(base_url=args.base, headers=headers, timeout=60, follow_redirects=False)
    failures = 0

    def check(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failures
        failures += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}{'  ' + detail if detail else ''}")

    r = c.get("/api/health")
    check("health", r.status_code == 200, str(r.status_code))
    r = c.get("/api/me")
    me = r.json() if r.status_code == 200 else {}
    profile = ["-p", args.token_profile] if args.token_profile else []
    expected = json.loads(subprocess.check_output(["databricks", "current-user", "me", *profile, "-o", "json"]))["userName"]
    check("queries run as the caller", me.get("sql_user") == expected == me.get("email"),
          f"warehouse current_user()={me.get('sql_user')}, header email={me.get('email')}, CLI user={expected}")
    schema = me.get("write_schema") or ""
    WORKFLOW = smoke_workflow(schema)
    r = c.get("/api/catalog")
    kinds = [t["kind"] for t in r.json().get("transformers", [])] if r.status_code == 200 else []
    check("catalog", len(kinds) >= 4, f"{len(kinds)} transformers")

    r = c.post("/api/compile", json={"workflow": WORKFLOW, "sql": "fatal.out"})
    body = r.json() if r.status_code == 200 else {}
    errs = [d for d in body.get("diagnostics", []) if d["severity"] == "error"]
    check("compile", r.status_code == 200 and not errs and "fatal.out" in body.get("outputs", {}), r.text[:200] if r.status_code != 200 or errs else f"ports {sorted(body['outputs'])}")

    t0 = time.time()
    r = c.post("/api/runs", json={"workflow": WORKFLOW, "targets": [
        {"kind": "preview", "port": "fatal.out", "limit": 50},
        {"kind": "count", "port": "crashes.out"},
        {"kind": "count", "port": "fatal.out"},
        {"kind": "describe", "port": "fatal.out"},
        {"kind": "preview", "port": "places.out", "limit": 50},
    ]})
    tickets = r.json().get("tickets", []) if r.status_code == 200 else []
    while any(t["state"] == "pending" for t in tickets):
        time.sleep(1)
        pend = [t for t in tickets if t["state"] == "pending"]
        polled = c.post("/api/runs/poll", json={"items": [{"statement_id": t["statement_id"], "resume": t["resume"]} for t in pend]}).json()["tickets"]
        it = iter(polled)
        tickets = [next(it) if t["state"] == "pending" else t for t in tickets]
    states = [t["state"] for t in tickets]
    check("runs", r.status_code == 200 and states == ["done"] * 5, f"{states} in {time.time() - t0:.1f}s" + ("" if states == ["done"] * 5 else f" {[t.get('error') for t in tickets if t['state'] == 'failed']}"))
    if states == ["done"] * 5:
        prev, n_all, n_buf, desc, places = (t["result"] for t in tickets)
        check("preview features", len(prev["features"]["features"]) == min(50, n_buf["count"]) and prev["geometry"]["types"].get("ST_Polygon", 0) > 0,
              f"{len(prev['features']['features'])} features, types {prev['geometry']['types']}, bbox {prev['geometry']['bbox']}")
        check("counts", n_all["count"] == n_buf["count"] > 0, f"crashes {n_all['count']}, buffered {n_buf['count']}")
        check("describe", any(col["name"] == "geom" and col["srid"] == 4326 for col in desc["columns"]), str([(col["name"], col["type"]) for col in desc["columns"]][-3:]))
        check("polygons preview", places["geometry"]["types"] == {"ST_Polygon": 22}, str(places["geometry"]["types"]))

    r = c.post(f"/api/workflows/{WORKFLOW['id']}/revisions", json={"base_rev": 0, "workflow": WORKFLOW})
    check("save rev 1", r.status_code == 200 and r.json().get("rev") == 1, r.text[:160])
    r = c.post(f"/api/workflows/{WORKFLOW['id']}/revisions", json={"base_rev": 0, "workflow": WORKFLOW})
    check("save is idempotent", r.status_code == 200 and r.json().get("rev") == 1, r.text[:160])
    changed = {**WORKFLOW, "name": WORKFLOW["name"] + " (edited)"}
    r = c.post(f"/api/workflows/{WORKFLOW['id']}/revisions", json={"base_rev": 0, "workflow": changed})
    check("stale save conflicts", r.status_code == 409, str(r.status_code))
    r = c.get(f"/api/workflows/{WORKFLOW['id']}")
    check("load", r.status_code == 200 and r.json()["rev"] == 1 and r.json()["workflow"]["nodes"].keys() == WORKFLOW["nodes"].keys(), r.text[:120])
    r = c.get("/api/tables/search", params={"q": "crash"})
    hits = r.json() if r.status_code == 200 else []
    check("table search", any(h["table"] == f"{schema}.vic_road_crashes" and h["geometry"] == "geometry" for h in hits), f"{len(hits)} hits")
    r = c.get("/" )
    check("spa", r.status_code in (200, 503), f"{r.status_code} {r.headers.get('content-type')}")
    print(f"\n{'ALL PASS' if not failures else f'{failures} FAILED'}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
