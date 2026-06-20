"""Command-line entry point for solving a project."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence

from openplant.errors import SimulationError
from openplant.io import load_project
from openplant.solver import SimulationSolver


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="openplant",
        description="Solve an OpenPlant material-balance project",
    )
    parser.add_argument("project", help="Path to a version 1.0 project JSON file")
    args = parser.parse_args(argv)

    try:
        project = load_project(args.project)
        output = SimulationSolver().solve(project).to_dict()
        exit_code = 0
    except (SimulationError, OSError, json.JSONDecodeError) as error:
        if isinstance(error, SimulationError):
            detail = {
                "code": error.code,
                "message": error.message,
                "context": error.context,
            }
        else:
            detail = {"code": type(error).__name__, "message": str(error)}
        output = {"status": "error", "error": detail}
        exit_code = 1

    print(json.dumps(output, indent=2, sort_keys=True))
    return exit_code

