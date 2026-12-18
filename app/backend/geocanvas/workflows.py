"""Saved workflows: write-once revision rows in a Unity Catalog table, written as the user.

A save names the revision it was based on. If someone saved since, the save is refused
with the stored head, so two tabs never overwrite each other silently. Re-sending the
same save is a no-op, which makes retries after a network error safe.
"""
from __future__ import annotations

import json

from pydantic import Field

from .compiler import Ident
from .domain import Doc, Workflow, WorkflowId, load_workflow
from .warehouse import Warehouse


class SaveRequest(Doc):
    base_rev: int = Field(0, ge=0)
    """The revision this document was loaded from, or 0 for a new workflow."""
    workflow: Workflow


class SavedRevision(Doc):
    id: WorkflowId
    rev: int
    name: str
    saved_by: str | None = None
    saved_at: str | None = None


class SaveConflict(Exception):
    def __init__(self, head: SavedRevision) -> None:
        super().__init__(f"workflow was saved since (head is revision {head.rev})")
        self.head = head


class WorkflowStore:
    def __init__(self, wh: Warehouse, table: str) -> None:
        self._wh = wh
        self._table = table
        self._t = Ident.table(table)

    def ensure(self) -> None:
        self._wh.rows(
            f"CREATE TABLE IF NOT EXISTS {self._t} (id STRING NOT NULL, rev INT NOT NULL, name STRING, doc STRING, "
            "doc_sha STRING, saved_by STRING, saved_at TIMESTAMP) COMMENT 'GeoCanvas saved workflows, one row per revision'"
        )

    def head(self, wf_id: str) -> SavedRevision | None:
        rows = self._wh.rows(f"SELECT id, rev, name, saved_by, CAST(saved_at AS STRING) AS saved_at FROM {self._t} "
                             "WHERE id = :id ORDER BY rev DESC LIMIT 1", params={"id": wf_id})
        return SavedRevision(id=rows[0]["id"], rev=int(rows[0]["rev"]), name=rows[0]["name"] or "", saved_by=rows[0]["saved_by"],
                             saved_at=rows[0]["saved_at"]) if rows else None

    def save(self, req: SaveRequest, user: str | None) -> SavedRevision:
        self.ensure()
        wf = req.workflow
        doc = wf.model_dump_json(by_alias=True)
        import hashlib
        sha = hashlib.sha256(doc.encode()).hexdigest()
        head = self.head(wf.id)
        if head and head.rev != req.base_rev:
            same = self._wh.rows(f"SELECT 1 AS hit FROM {self._t} WHERE id = :id AND rev = :rev AND doc_sha = :sha",
                                 params={"id": wf.id, "rev": str(head.rev), "sha": sha})
            if same:
                return head
            raise SaveConflict(head)
        rev = req.base_rev + 1
        self._wh.rows(
            f"MERGE INTO {self._t} t USING (SELECT :id AS id, CAST(:rev AS INT) AS rev) s ON t.id = s.id AND t.rev = s.rev "
            "WHEN NOT MATCHED THEN INSERT (id, rev, name, doc, doc_sha, saved_by, saved_at) "
            "VALUES (:id, CAST(:rev AS INT), :name, :doc, :sha, :user, current_timestamp())",
            params={"id": wf.id, "rev": str(rev), "name": wf.name, "doc": doc, "sha": sha, "user": user or ""},
        )
        saved = self.head(wf.id)
        if saved is None or saved.rev != rev:
            raise SaveConflict(saved or SavedRevision(id=wf.id, rev=0, name=wf.name))
        return saved

    def load(self, wf_id: str, rev: int | None = None) -> tuple[Workflow, int] | None:
        self.ensure()
        cond = "AND rev = CAST(:rev AS INT)" if rev else ""
        rows = self._wh.rows(f"SELECT doc, rev FROM {self._t} WHERE id = :id {cond} ORDER BY rev DESC LIMIT 1",
                             params={"id": wf_id, **({"rev": str(rev)} if rev else {})})
        if not rows:
            return None
        return load_workflow(json.loads(rows[0]["doc"])), int(rows[0]["rev"])

    def list(self, limit: int = 50) -> list[SavedRevision]:
        self.ensure()
        rows = self._wh.rows(
            f"SELECT id, max(rev) AS rev, max_by(name, rev) AS name, max_by(saved_by, rev) AS saved_by, "
            f"CAST(max(saved_at) AS STRING) AS saved_at FROM {self._t} GROUP BY id ORDER BY saved_at DESC LIMIT {int(limit)}")
        return [SavedRevision(id=r["id"], rev=int(r["rev"]), name=r["name"] or "", saved_by=r["saved_by"], saved_at=r["saved_at"]) for r in rows]
