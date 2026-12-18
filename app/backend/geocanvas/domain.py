"""The workflow document and the edit vocabulary.

These models are the wire authority: FastAPI's OpenAPI is generated from them and the
frontend types are generated from that (scripts/gen_types.sh). Only the browser reducer
applies commands. The server parses them at its boundary (agent tool arguments) and
derives the agent's `apply_edits` schema from them.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal, Mapping, Union

from pydantic import BaseModel, ConfigDict, Field, JsonValue, StringConstraints

SLUG = r"^[a-z][a-z0-9_]{0,39}$"
PORT_KEY = r"^[a-z][a-z0-9_]{0,39}\.[a-z][a-z0-9_]{0,39}$"

NodeId = Annotated[str, StringConstraints(pattern=SLUG)]
PortName = Annotated[str, StringConstraints(pattern=SLUG)]
Kind = Annotated[str, StringConstraints(pattern=SLUG)]
PortKey = Annotated[str, StringConstraints(pattern=PORT_KEY)]
"""A port as "node.port" on the wire, in commands, diagnostics and prompts."""
WorkflowId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{8,64}$")]


@dataclass(frozen=True, slots=True)
class PortRef:
    node: str
    port: str

    @classmethod
    def parse(cls, text: str) -> PortRef:
        node, sep, port = text.partition(".")
        if not sep or not node or not port or "." in port:
            raise ValueError(f"port must look like node.port, got {text!r}")
        return cls(node, port)

    def __str__(self) -> str:
        return f"{self.node}.{self.port}"


class Doc(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, populate_by_name=True)


class Position(Doc):
    x: float
    y: float


class NodeDoc(Doc):
    kind: Kind
    params: dict[str, JsonValue] = {}
    """Stored as written ("50 m"). The transformer's params model parses it at compile time."""
    position: Position = Position(x=0, y=0)
    label: str | None = None


class EdgeDoc(Doc):
    """An edge is identified by its two endpoints. There are no edge ids."""

    from_: PortKey = Field(alias="from")
    to: PortKey


class Workflow(Doc):
    schema_version: Literal[1] = 1
    id: WorkflowId
    name: str = "Untitled workflow"
    nodes: dict[NodeId, NodeDoc] = {}
    """Keyed by id, so a duplicate id cannot be represented."""
    edges: tuple[EdgeDoc, ...] = ()
    """An input port may receive several edges. The compiler unions them by column name."""


def load_workflow(raw: Mapping[str, Any]) -> Workflow:
    """The one entry point for untrusted documents (saved revisions, imports)."""
    return Workflow.model_validate(dict(raw))


# ---- Edit vocabulary. Every command is idempotent and a batch applies atomically.


class AddNode(Doc):
    op: Literal["add_node"] = "add_node"
    id: NodeId | None = None
    """None lets the reducer pick `<kind>_<n>`."""
    kind: Kind
    params: dict[str, JsonValue] = {}
    position: Position | None = None
    """None places the node to the right of its upstream node."""
    connect_from: PortKey | None = None
    """Wire this output port to the new node's first input."""


class InsertNode(Doc):
    """Splice a new node into an existing edge."""

    op: Literal["insert_node"] = "insert_node"
    id: NodeId | None = None
    kind: Kind
    params: dict[str, JsonValue] = {}
    on: EdgeDoc


class SetParams(Doc):
    """Merge patch. A null value resets that parameter to its default."""

    op: Literal["set_params"] = "set_params"
    id: NodeId
    params: dict[str, JsonValue]


class SetLabel(Doc):
    op: Literal["set_label"] = "set_label"
    id: NodeId
    label: str | None


class MoveNodes(Doc):
    """Positions never affect SQL, fingerprints or caches."""

    op: Literal["move_nodes"] = "move_nodes"
    positions: dict[NodeId, Position]


class Connect(Doc):
    op: Literal["connect"] = "connect"
    from_: PortKey = Field(alias="from")
    to: PortKey


class Disconnect(Doc):
    op: Literal["disconnect"] = "disconnect"
    from_: PortKey = Field(alias="from")
    to: PortKey


class RemoveNodes(Doc):
    """Also removes every edge touching the nodes. Removing a missing id is a no-op."""

    op: Literal["remove_nodes"] = "remove_nodes"
    ids: tuple[NodeId, ...]


class LoadWorkflow(Doc):
    """Replace the whole document. Undoable like any other command."""

    op: Literal["load"] = "load"
    workflow: Workflow


Command = Annotated[
    Union[AddNode, InsertNode, SetParams, SetLabel, MoveNodes, Connect, Disconnect, RemoveNodes, LoadWorkflow],
    Field(discriminator="op"),
]

AgentEdit = Annotated[
    Union[AddNode, InsertNode, SetParams, SetLabel, Connect, Disconnect, RemoveNodes],
    Field(discriminator="op"),
]
"""The subset the model may send. Layout and document replacement stay with the human."""
