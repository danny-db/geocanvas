"""Live checks of one agent turn against the workspace's model endpoint.

    .venv/bin/python scripts/agent_smoke.py
    .venv/bin/python scripts/agent_smoke.py --endpoint databricks-claude-sonnet-5-5

(a) An empty workflow and a build prompt must return apply_edits with real kinds that
    read <GEOCANVAS_WRITE_SCHEMA>.vic_sa2 and buffer it by 100 m, wired so the result
    compiles with zero errors against the real table schema.
(b) Feeding back a successful apply_edits result must return a preview of a real port
    (a count-only run alongside it is fine), or a final answer.
Prints latency, prompt tokens and the parsed calls for each. Exit code 1 if a check fails.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))

from databricks.sdk import WorkspaceClient  # noqa: E402

from geocanvas.agent import (  # noqa: E402
    AgentTurnRequest, AgentTurnResponse, ApplyEditsCall, InvalidToolCall, PreviewCall, RunCall, ToolMessage, UserMessage, agent_turn,
)
from geocanvas.catalog.spec import Catalog  # noqa: E402
from geocanvas.compiler import CompilePolicy, CompiledWorkflow, Severity, compile_workflow  # noqa: E402
from geocanvas.domain import AddNode, Connect, SetParams, Workflow  # noqa: E402
from geocanvas.llm import ModelClient  # noqa: E402
from geocanvas.warehouse import SchemaResolver, Warehouse  # noqa: E402

PROFILE = os.getenv("DATABRICKS_CONFIG_PROFILE")  # unset: the SDK's default auth
WAREHOUSE_ID = os.getenv("GEOCANVAS_WAREHOUSE_ID") or sys.exit("export GEOCANVAS_WAREHOUSE_ID (the SQL warehouse id) first")
WRITE_SCHEMA = tuple((os.getenv("GEOCANVAS_WRITE_SCHEMA") or sys.exit("export GEOCANVAS_WRITE_SCHEMA (catalog.schema) first")).split("."))
POLICY = CompilePolicy(write_schema=WRITE_SCHEMA, reserved_tables=frozenset({f"{'.'.join(WRITE_SCHEMA)}.workflows"}))
PROMPT = "Read the Victorian SA2 boundaries and buffer each one by 100 m"
SA2 = f"{'.'.join(WRITE_SCHEMA)}.vic_sa2"

CATALOG = Catalog.discover()


def apply(wf: Workflow, edits) -> tuple[Workflow, list[str]]:
    """Just enough of the browser reducer for a build on an empty canvas."""
    nodes = {nid: n.model_dump(by_alias=True) for nid, n in wf.nodes.items()}
    edges = [e.model_dump(by_alias=True) for e in wf.edges]
    created = []
    for e in edits:
        if isinstance(e, AddNode):
            nid = e.id or f"{e.kind}_{len(nodes) + 1}"
            nodes[nid] = {"kind": e.kind, "params": e.params}
            created.append(nid)
            if e.connect_from:
                edges.append({"from": e.connect_from, "to": f"{nid}.{CATALOG.get(e.kind).inputs[0].name}"})
        elif isinstance(e, Connect):
            edges.append({"from": e.from_, "to": e.to})
        elif isinstance(e, SetParams):
            merged = {**nodes[e.id]["params"], **e.params}
            nodes[e.id]["params"] = {k: v for k, v in merged.items() if v is not None}
        else:
            raise ValueError(f"the smoke reducer does not handle {e.op}")
    return Workflow.model_validate({"id": wf.id, "name": wf.name, "nodes": nodes, "edges": edges}), created


def compile_live(wf: Workflow, wh: Warehouse, resolver: SchemaResolver) -> CompiledWorkflow:
    tables = [n.params["table"] for n in wf.nodes.values() if n.kind == "read_table" and isinstance(n.params.get("table"), str)]
    schemas = resolver.resolve(wh, "smoke", tables)
    return compile_workflow(wf, lambda name: schemas.get(name), catalog=CATALOG, policy=POLICY)


def turn(model: ModelClient, wf: Workflow, compiled: CompiledWorkflow, messages: list) -> AgentTurnResponse:
    """Round-trip the request through JSON, as the browser sends it."""
    req = AgentTurnRequest.model_validate_json(AgentTurnRequest(workflow=wf, messages=messages).model_dump_json(by_alias=True))
    return agent_turn(req, catalog=CATALOG, compiled=compiled, model=model)


def report(label: str, resp: AgentTurnResponse, problems: list[str]) -> None:
    usage = resp.usage or {}
    print(f"({label}) {'PASS' if not problems else 'FAIL'}  {resp.elapsed_ms / 1000:.1f} s  prompt {usage.get('prompt_tokens')} tokens  "
          f"completion {usage.get('completion_tokens')}  model {resp.model}")
    for c in resp.message.calls:
        payload = c.args.model_dump(mode="json", by_alias=True, exclude_defaults=True) if not isinstance(c, InvalidToolCall) else {"error": c.error}
        print(f"    {getattr(c, 'tool', '?')}: {json.dumps(payload)}")
    if resp.message.text:
        print(f"    text: {resp.message.text[:400]!r}")
    for p in problems:
        print(f"    problem: {p}")


def check_build(resp: AgentTurnResponse, wf: Workflow) -> tuple[list[str], Workflow | None, list[str]]:
    calls = resp.message.calls
    problems = [f"invalid call {c.name}: {c.error}" for c in calls if isinstance(c, InvalidToolCall)]
    builds = [c for c in calls if isinstance(c, ApplyEditsCall)]
    if not builds:
        return problems + ["no apply_edits call"], None, []
    if len(builds) != len(calls):
        problems.append(f"expected only apply_edits, got {[getattr(c, 'tool', c) for c in calls]}")
    created: list[str] = []
    for call in builds:
        problems += [f"unknown kind {e.kind}" for e in call.args.edits if isinstance(e, AddNode) and e.kind not in CATALOG.kinds]
        try:
            wf, made = apply(wf, call.args.edits)
        except (ValueError, KeyError) as e:
            return problems + [str(e)], None, []
        created += made
    readers = [nid for nid, n in wf.nodes.items() if n.kind == "read_table" and str(n.params.get("table", "")).lower() == SA2]
    buffers = [nid for nid, n in wf.nodes.items() if n.kind == "buffer"]
    if not readers:
        problems.append(f"no read_table node reads {SA2}")
    if not buffers:
        problems.append("no buffer node")
    for b in buffers:
        metres = CATALOG.get("buffer").params.model_validate(wf.nodes[b].params).distance.metres
        if metres != 100:
            problems.append(f"{b} buffers {metres} m, expected 100 m")
    wired = {(e.from_, e.to) for e in wf.edges}
    if readers and buffers and not any((f"{r}.out", f"{b}.in") in wired for r in readers for b in buffers):
        problems.append(f"no edge from {readers[0]}.out to a buffer input; edges are {sorted(wired)}")
    return problems, wf, created


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--endpoint", default="databricks-claude-opus-5-5")
    ap.add_argument("--fallback", default="databricks-claude-sonnet-5-5")
    opts = ap.parse_args()
    w = WorkspaceClient(profile=PROFILE)
    model = ModelClient(w, opts.endpoint, opts.fallback)
    wh, resolver = Warehouse(w, WAREHOUSE_ID), SchemaResolver()
    print(f"catalog {CATALOG.manifest().version}: {len(CATALOG)} kinds; endpoint {opts.endpoint}, fallback {opts.fallback}")

    empty = Workflow(id=str(uuid.uuid4()), name="Smoke test")
    first = [UserMessage(text=PROMPT)]
    resp_a = turn(model, empty, compile_workflow(empty, lambda _t: None, catalog=CATALOG, policy=POLICY), first)
    problems, built, created = check_build(resp_a, empty)
    compiled = None
    if built is not None:
        compiled = compile_live(built, wh, resolver)
        problems += [f"compile {d.code.value} at {d.node}: {d.message}" for d in compiled.diagnostics if d.severity is Severity.ERROR]
    report("a", resp_a, problems)
    if problems or compiled is None:
        return 1

    wire = compiled.to_wire(CATALOG.manifest().version)
    results = [ToolMessage(call_id=c.id, name="apply_edits", ok=True, result={
        "kind": "apply_edits", "applied": True, "errors": [], "created": created,
        "diagnostics": [d.model_dump(mode="json") for d in compiled.diagnostics],
        "ports": {p: [c.model_dump(mode="json") for c in cols] for p, cols in wire.outputs.items() if p.split(".")[0] in created},
    }) for c in resp_a.message.calls]
    resp_b = turn(model, built, compiled, [*first, resp_a.message, *results])
    ports = {str(p) for p in compiled.outputs}
    calls = resp_b.message.calls
    problems = [f"invalid call {c.name}: {c.error}" for c in calls if isinstance(c, InvalidToolCall)]
    if calls:
        checks = [c for c in calls if isinstance(c, PreviewCall) or (isinstance(c, RunCall) and not c.args.write)]
        problems += [f"expected preview, or run without writes; got {c.model_dump_json(exclude={'id'})}" for c in calls
                     if c not in checks and not isinstance(c, InvalidToolCall)]
        problems += [f"preview of a missing port {c.args.port}" for c in checks if isinstance(c, PreviewCall) and c.args.port not in ports]
        if not any(isinstance(c, PreviewCall) for c in calls):
            problems.append("no preview call")
    elif not resp_b.message.text:
        problems.append("neither a preview call nor a final answer")
    report("b", resp_b, problems)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
