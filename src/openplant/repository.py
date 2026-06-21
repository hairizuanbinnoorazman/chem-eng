"""SQLite persistence for local-first OpenPlant projects."""

from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from uuid import uuid4

from openplant.schemas import ProjectSchema


class ProjectRepository:
    def __init__(self, database_path: str | Path) -> None:
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    document TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )

    def list(self) -> list[dict[str, str]]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT id, name, created_at, updated_at FROM projects ORDER BY updated_at DESC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get(self, project_id: str) -> dict[str, object] | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM projects WHERE id = ?", (project_id,)
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row["id"],
            "name": row["name"],
            "project": json.loads(row["document"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def create(self, project: ProjectSchema) -> dict[str, object]:
        project_id = str(uuid4())
        now = datetime.now(UTC).isoformat()
        document = project.model_dump_json(exclude_none=True)
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO projects (id, name, document, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (project_id, project.name, document, now, now),
            )
        stored = self.get(project_id)
        assert stored is not None
        return stored

    def update(self, project_id: str, project: ProjectSchema) -> dict[str, object] | None:
        now = datetime.now(UTC).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE projects SET name = ?, document = ?, updated_at = ? WHERE id = ?",
                (project.name, project.model_dump_json(exclude_none=True), now, project_id),
            )
        if cursor.rowcount == 0:
            return None
        return self.get(project_id)

    def delete(self, project_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM projects WHERE id = ?", (project_id,)
            )
        return cursor.rowcount > 0
