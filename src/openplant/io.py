"""JSON input/output helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from openplant.models import Project


def load_project(path: str | Path) -> Project:
    with Path(path).open(encoding="utf-8") as file:
        data: dict[str, Any] = json.load(file)
    return Project.from_dict(data)


def dump_project(project: Project, path: str | Path) -> None:
    with Path(path).open("w", encoding="utf-8") as file:
        json.dump(project.to_dict(), file, indent=2, sort_keys=True)
        file.write("\n")

