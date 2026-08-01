"""FastAPI application for the OpenPlant browser client."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from openplant.errors import SimulationError
from openplant.io import load_project
from openplant.models import ChemicalComponent, MaterialState
from openplant.phase_equilibrium import RaoultLawPackage
from openplant.repository import ProjectRepository
from openplant.schemas import (
    ProjectSchema,
    ProjectSummarySchema,
    SaveProjectRequest,
    SolveRequest,
    StoredProjectSchema,
    EvaluateFeedRequest,
)
from openplant.solver import SimulationSolver

ROOT = Path(__file__).resolve().parents[2]


def create_app(database_path: str | Path | None = None) -> FastAPI:
    path = Path(
        database_path
        or os.environ.get("OPENPLANT_DB_PATH", ROOT / ".openplant" / "openplant.db")
    )
    repository = ProjectRepository(path)
    application = FastAPI(
        title="OpenPlant API",
        version="0.4.0",
        description="Versioned project persistence and inspectable process simulation",
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @application.exception_handler(SimulationError)
    async def simulation_error_handler(
        request: Request, error: SimulationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "detail": {
                    "code": error.code,
                    "message": error.message,
                    "context": error.context,
                }
            },
        )

    @application.get("/api/v1/health")
    async def health() -> dict[str, str]:
        return {"status": "ok", "schema_version": "1.0"}

    @application.post("/api/v1/solve")
    async def solve(request: SolveRequest) -> dict[str, Any]:
        try:
            return SimulationSolver().solve(request.project.to_domain()).to_dict()
        except SimulationError as error:
            raise HTTPException(
                status_code=422,
                detail={"code": error.code, "message": error.message, "context": error.context},
            ) from error

    @application.post("/api/v1/feed/evaluate")
    async def evaluate_feed(request: EvaluateFeedRequest) -> dict[str, Any]:
        components = tuple(
            ChemicalComponent.from_dict(item.model_dump(exclude_none=True))
            for item in request.components
        )
        state = MaterialState.from_dict(request.state)
        equilibrium = RaoultLawPackage(components).equilibrium_state(state)
        descriptions = {
            "liquid": "The feed is below its bubble boundary at these conditions.",
            "vapor": "The feed is above its dew boundary at these conditions.",
            "two-phase": "Liquid and vapor coexist at these conditions.",
        }
        return {
            "valid": True,
            "phase": equilibrium.phase,
            "vapor_fraction": equilibrium.vapor_fraction,
            "molar_enthalpy": {
                "value": equilibrium.molar_enthalpy,
                "unit": "J/mol",
            },
            "description": descriptions[equilibrium.phase or "liquid"],
            "method": "Antoine vapor pressure with ideal Raoult law",
            "state": {
                **request.state,
                "phase": equilibrium.phase,
                "vapor_fraction": equilibrium.vapor_fraction,
                "molar_enthalpy": {
                    "value": equilibrium.molar_enthalpy,
                    "unit": "J/mol",
                },
            },
        }

    @application.get(
        "/api/v1/projects", response_model=list[ProjectSummarySchema]
    )
    async def list_projects() -> list[dict[str, str]]:
        return repository.list()

    @application.post(
        "/api/v1/projects", response_model=StoredProjectSchema, status_code=201
    )
    async def create_project(request: SaveProjectRequest) -> dict[str, object]:
        request.project.to_domain()
        return repository.create(request.project)

    @application.get("/api/v1/projects/{project_id}", response_model=StoredProjectSchema)
    async def get_project(project_id: str) -> dict[str, object]:
        stored = repository.get(project_id)
        if stored is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return stored

    @application.put("/api/v1/projects/{project_id}", response_model=StoredProjectSchema)
    async def update_project(
        project_id: str, request: SaveProjectRequest
    ) -> dict[str, object]:
        request.project.to_domain()
        stored = repository.update(project_id, request.project)
        if stored is None:
            raise HTTPException(status_code=404, detail="Project not found")
        return stored

    @application.delete("/api/v1/projects/{project_id}", status_code=204)
    async def delete_project(project_id: str) -> None:
        if not repository.delete(project_id):
            raise HTTPException(status_code=404, detail="Project not found")

    @application.get("/api/v1/examples")
    async def list_examples() -> list[dict[str, str]]:
        return [
            {"id": path.stem, "name": load_project(path).name}
            for path in sorted((ROOT / "examples").glob("*.json"))
        ]

    @application.get("/api/v1/examples/{example_id}", response_model=ProjectSchema)
    async def get_example(example_id: str) -> dict[str, Any]:
        path = ROOT / "examples" / f"{example_id}.json"
        if not path.is_file() or path.parent != (ROOT / "examples"):
            raise HTTPException(status_code=404, detail="Example not found")
        return load_project(path).to_dict()

    web_dist = ROOT / "web" / "dist"
    if web_dist.is_dir():
        assets = web_dist / "assets"
        if assets.is_dir():
            application.mount("/assets", StaticFiles(directory=assets), name="assets")

        @application.get("/{path:path}", include_in_schema=False)
        async def browser_application(path: str) -> FileResponse:
            candidate = web_dist / path
            if candidate.is_file() and web_dist in candidate.parents:
                return FileResponse(candidate)
            return FileResponse(web_dist / "index.html")

    return application


app = create_app()


def run() -> None:
    import uvicorn

    uvicorn.run("openplant.api:app", host="127.0.0.1", port=8000, reload=False)
