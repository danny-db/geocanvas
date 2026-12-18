"""The parameter editor's attribute suggestions come from the compile result's `inputs`."""
from __future__ import annotations

import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "app" / "backend"))

from geocanvas.catalog.spec import Catalog  # noqa: E402
from geocanvas.compiler import CompilePolicy, compile_workflow  # noqa: E402
from geocanvas.domain import PortRef, Workflow  # noqa: E402

CATALOG = Catalog.discover()
POLICY = CompilePolicy(write_schema=("danny_catalog", "geocanvas"))
POINTS = {"kind": "create_features", "params": {"features": [{"wkt": "POINT(144.96 -37.81)", "attributes": {"severity": "Fatal accident"}}]}}


def compiled(nodes, edges):
    wf = Workflow.model_validate({"id": str(uuid.uuid4()), "name": "t", "nodes": nodes, "edges": edges})
    return compile_workflow(wf, lambda _table: None, catalog=CATALOG, policy=POLICY)


def test_a_node_with_an_empty_required_param_still_exposes_its_input_columns():
    # A new Test Condition has no condition yet: that is exactly when the editor should suggest attributes.
    cw = compiled({"pts": POINTS, "test": {"kind": "test_condition", "params": {}}}, [{"from": "pts.out", "to": "test.in"}])
    assert [c.name for c in cw.inputs[PortRef("test", "in")].columns] == ["severity", "geom"]
    wire = cw.to_wire(CATALOG.manifest().version)
    assert [c.name for c in wire.inputs["test.in"]] == ["severity", "geom"]
    # the node itself is still reported and not compiled
    assert [(d.node, d.code.value) for d in cw.diagnostics] == [("test", "bad_params")]
    assert PortRef("test", "passed") not in cw.outputs


def test_an_unconnected_node_with_bad_params_has_no_inputs():
    cw = compiled({"test": {"kind": "test_condition", "params": {}}}, [])
    assert not cw.inputs
