"""Pydantic API contract for versioned OpenPlant projects."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from openplant.models import Project


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class QuantitySchema(StrictModel):
    value: float
    unit: str = Field(min_length=1)


class ComponentSchema(StrictModel):
    id: str = Field(min_length=1)
    name: str = Field(min_length=1)
    formula: str | None = None
    inchi_key: str | None = None
    cas_number: str | None = None
    ideal_properties: dict[str, Any] | None = None


class MaterialStateSchema(StrictModel):
    molar_flow: QuantitySchema
    mole_fractions: dict[str, float]
    temperature: QuantitySchema | None = None
    pressure: QuantitySchema | None = None
    phase: str | None = None
    vapor_fraction: float | None = None
    molar_enthalpy: QuantitySchema | None = None


class UnitSchema(StrictModel):
    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    parameters: dict[str, Any] = Field(default_factory=dict)


class PortReferenceSchema(StrictModel):
    unit: str = Field(min_length=1)
    port: str = Field(min_length=1)


class ConnectionSchema(StrictModel):
    id: str = Field(min_length=1)
    source: PortReferenceSchema
    target: PortReferenceSchema


class FlowsheetSchema(StrictModel):
    units: list[UnitSchema]
    connections: list[ConnectionSchema]


class ProjectSchema(StrictModel):
    schema_version: str = "1.0"
    name: str = Field(min_length=1)
    components: list[ComponentSchema]
    flowsheet: FlowsheetSchema

    def to_domain(self) -> Project:
        return Project.from_dict(self.model_dump(exclude_none=True))


class SolveRequest(StrictModel):
    project: ProjectSchema


class EvaluateFeedRequest(StrictModel):
    components: list[ComponentSchema]
    # Deliberately raw: live editors must be able to submit incomplete or
    # malformed drafts so the domain layer returns the same structured errors
    # used by project validation and solving.
    state: dict[str, Any]


class SaveProjectRequest(StrictModel):
    project: ProjectSchema


class StoredProjectSchema(StrictModel):
    id: str
    name: str
    project: ProjectSchema
    created_at: str
    updated_at: str


class ProjectSummarySchema(StrictModel):
    id: str
    name: str
    created_at: str
    updated_at: str
