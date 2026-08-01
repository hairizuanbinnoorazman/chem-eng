"""Acyclic sequential-modular material-balance solver."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from openplant.errors import DegreesOfFreedomError, SimulationError, ValidationError
from openplant.models import Connection, MaterialState, Project, UnitDefinition
from openplant.operations import OperationWarning, operation_for
from openplant.phase_equilibrium import RaoultLawPackage
from openplant.thermo import IdealThermodynamicPackage

@dataclass(frozen=True, slots=True)
class ResidualTolerance:
    absolute: float
    relative: float

    def to_dict(self) -> dict[str, float]:
        return {"absolute": self.absolute, "relative": self.relative}


TOLERANCE_POLICY = {
    "total_molar_flow": ResidualTolerance(absolute=1e-10, relative=1e-8),
    "component_molar_flow": ResidualTolerance(absolute=1e-10, relative=1e-8),
    "energy": ResidualTolerance(absolute=1e-6, relative=1e-7),
}


@dataclass(frozen=True, slots=True)
class Residual:
    unit_id: str
    quantity: str
    component_id: str | None
    value: float
    normalized_value: float
    passed: bool
    tolerance: ResidualTolerance

    def to_dict(self) -> dict[str, Any]:
        return {
            "unit_id": self.unit_id,
            "quantity": self.quantity,
            "component_id": self.component_id,
            "value": self.value,
            "normalized_value": self.normalized_value,
            "passed": self.passed,
            "tolerance": self.tolerance.to_dict(),
        }


@dataclass(frozen=True, slots=True)
class DegreesOfFreedomReport:
    flowsheet: int
    by_unit: dict[str, int]

    def to_dict(self) -> dict[str, Any]:
        return {"flowsheet": self.flowsheet, "by_unit": self.by_unit}


@dataclass(frozen=True, slots=True)
class SolveResult:
    status: str
    streams: dict[str, MaterialState]
    degrees_of_freedom: DegreesOfFreedomReport
    residuals: tuple[Residual, ...]
    boundary_residuals: tuple[Residual, ...]
    warnings: tuple[OperationWarning, ...]
    execution_order: tuple[str, ...]
    unit_calculations: dict[str, dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            # A successful acyclic solve is the steady-state criterion used by
            # OpenPlant: the model is fully specified and every reported
            # conservation residual is within its scale-aware tolerance.
            "steady_state_reached": self.status == "solved",
            "streams": {
                stream_id: state.to_dict()
                for stream_id, state in sorted(self.streams.items())
            },
            "degrees_of_freedom": self.degrees_of_freedom.to_dict(),
            "residuals": [residual.to_dict() for residual in self.residuals],
            "boundary_residuals": [
                residual.to_dict() for residual in self.boundary_residuals
            ],
            "tolerance_policy": {
                quantity: tolerance.to_dict()
                for quantity, tolerance in TOLERANCE_POLICY.items()
            },
            "warnings": [warning.to_dict() for warning in self.warnings],
            "execution_order": list(self.execution_order),
            "unit_calculations": self.unit_calculations,
        }


class SimulationSolver:
    def analyze_degrees_of_freedom(
        self, project: Project
    ) -> DegreesOfFreedomReport:
        self._validate_project(project)
        by_unit = {
            unit.id: operation_for(unit).degrees_of_freedom(unit)
            for unit in project.flowsheet.units
        }
        return DegreesOfFreedomReport(
            flowsheet=sum(by_unit.values()),
            by_unit=by_unit,
        )

    def solve(self, project: Project) -> SolveResult:
        units, incoming, outgoing = self._validate_project(project)
        dof = self.analyze_degrees_of_freedom(project)
        if dof.flowsheet != 0:
            raise DegreesOfFreedomError(
                "FLOWSHEET_UNDERSPECIFIED",
                "Flowsheet has unresolved degrees of freedom",
                {
                    "flowsheet_degrees_of_freedom": dof.flowsheet,
                    "by_unit": dof.by_unit,
                },
            )

        order = self._topological_order(units, project.flowsheet.connections)
        thermo = RaoultLawPackage(project.components)
        streams: dict[str, MaterialState] = {}
        residuals: list[Residual] = []
        warnings: list[OperationWarning] = []
        unit_calculations: dict[str, dict[str, Any]] = {}

        for unit_id in order:
            definition = units[unit_id]
            operation = operation_for(definition)
            inputs = {
                connection.target_port: streams[connection.id]
                for connection in incoming[unit_id]
            }
            result = operation.solve(definition, inputs, thermo)
            warnings.extend(result.warnings)
            if result.calculations:
                unit_calculations[unit_id] = result.calculations

            for connection in outgoing[unit_id]:
                try:
                    streams[connection.id] = result.outputs[connection.source_port]
                except KeyError as exc:
                    raise ValidationError(
                        "MISSING_UNIT_OUTPUT",
                        "Unit did not calculate a connected outlet",
                        {
                            "unit_id": unit_id,
                            "port": connection.source_port,
                            "connection_id": connection.id,
                        },
                    ) from exc

            unit_outputs = {
                port: state
                for port, state in result.outputs.items()
                if any(
                    connection.source_port == port
                    for connection in outgoing[unit_id]
                )
            }
            residuals.extend(
                self._material_residuals(
                    unit_id,
                    inputs,
                    unit_outputs,
                    result.calculations.get("component_generation"),
                )
            )
            residuals.extend(
                self._energy_residuals(
                    unit_id, inputs, unit_outputs, result.calculations, thermo
                )
            )

        boundary_residuals = self._boundary_residuals(
            units,
            incoming,
            outgoing,
            streams,
            unit_calculations,
            thermo,
        )
        passed = all(
            residual.passed for residual in (*residuals, *boundary_residuals)
        )
        return SolveResult(
            status="solved" if passed else "failed_conservation",
            streams=streams,
            degrees_of_freedom=dof,
            residuals=tuple(residuals),
            boundary_residuals=tuple(boundary_residuals),
            warnings=tuple(warnings),
            execution_order=tuple(order),
            unit_calculations=unit_calculations,
        )

    def _boundary_residuals(
        self,
        units: dict[str, UnitDefinition],
        incoming: dict[str, list[Connection]],
        outgoing: dict[str, list[Connection]],
        streams: dict[str, MaterialState],
        unit_calculations: dict[str, dict[str, Any]],
        thermo: IdealThermodynamicPackage,
    ) -> list[Residual]:
        feeds = {
            connection.id: streams[connection.id]
            for unit_id, unit in units.items()
            if unit.type == "source"
            for connection in outgoing[unit_id]
        }
        products = {
            connection.id: streams[connection.id]
            for unit_id, unit in units.items()
            if unit.type == "sink"
            for connection in incoming[unit_id]
        }
        if not feeds or not products:
            return []

        component_generation: dict[str, float] = {}
        for calculation in unit_calculations.values():
            for component_id, generation in calculation.get(
                "component_generation", {}
            ).items():
                component_generation[component_id] = (
                    component_generation.get(component_id, 0.0) + float(generation)
                )
        residuals = self._material_residuals(
            "flowsheet", feeds, products, component_generation
        )
        energy_transfer = sum(
            float(calculation["energy_transfer"]["value"])
            for calculation in unit_calculations.values()
            if "energy_transfer" in calculation
        )
        energy_adjustment = sum(
            float(calculation.get("energy_balance_adjustment", 0.0))
            for calculation in unit_calculations.values()
        )
        residuals.extend(
            self._energy_residuals(
                "flowsheet",
                feeds,
                products,
                {
                    "energy_transfer": {"value": energy_transfer},
                    "energy_balance_adjustment": energy_adjustment,
                },
                thermo,
            )
        )
        return residuals

    def try_solve(self, project: Project) -> dict[str, Any]:
        try:
            return self.solve(project).to_dict()
        except SimulationError as error:
            return {
                "status": "error",
                "error": {
                    "code": error.code,
                    "message": error.message,
                    "context": error.context,
                },
            }

    def _validate_project(
        self, project: Project
    ) -> tuple[
        dict[str, UnitDefinition],
        dict[str, list[Connection]],
        dict[str, list[Connection]],
    ]:
        component_ids = [component.id for component in project.components]
        _ensure_unique(component_ids, "component")
        unit_ids = [unit.id for unit in project.flowsheet.units]
        _ensure_unique(unit_ids, "unit")
        connection_ids = [
            connection.id for connection in project.flowsheet.connections
        ]
        _ensure_unique(connection_ids, "connection")

        units = {unit.id: unit for unit in project.flowsheet.units}
        incoming = {unit_id: [] for unit_id in units}
        outgoing = {unit_id: [] for unit_id in units}
        occupied_targets: set[tuple[str, str]] = set()
        occupied_sources: set[tuple[str, str]] = set()

        for unit in units.values():
            operation_for(unit)

        for connection in project.flowsheet.connections:
            if connection.source_unit not in units or connection.target_unit not in units:
                raise ValidationError(
                    "UNKNOWN_CONNECTION_UNIT",
                    "Connection references an unknown unit",
                    {"connection_id": connection.id},
                )
            source_operation = operation_for(units[connection.source_unit])
            target_operation = operation_for(units[connection.target_unit])
            if connection.source_port not in source_operation.outlet_ports(
                units[connection.source_unit]
            ):
                raise ValidationError(
                    "UNKNOWN_SOURCE_PORT",
                    "Connection references an unknown outlet port",
                    {
                        "connection_id": connection.id,
                        "unit_id": connection.source_unit,
                        "port": connection.source_port,
                    },
                )
            if connection.target_port not in target_operation.inlet_ports(
                units[connection.target_unit]
            ):
                raise ValidationError(
                    "UNKNOWN_TARGET_PORT",
                    "Connection references an unknown inlet port",
                    {
                        "connection_id": connection.id,
                        "unit_id": connection.target_unit,
                        "port": connection.target_port,
                    },
                )
            target_key = (connection.target_unit, connection.target_port)
            if target_key in occupied_targets:
                raise ValidationError(
                    "MULTIPLE_CONNECTIONS_TO_INLET",
                    "An inlet port can have only one connection",
                    {"unit_id": target_key[0], "port": target_key[1]},
                )
            source_key = (connection.source_unit, connection.source_port)
            if source_key in occupied_sources:
                raise ValidationError(
                    "MULTIPLE_CONNECTIONS_FROM_OUTLET",
                    "Use a splitter instead of connecting one outlet multiple times",
                    {"unit_id": source_key[0], "port": source_key[1]},
                )
            occupied_targets.add(target_key)
            occupied_sources.add(source_key)
            outgoing[connection.source_unit].append(connection)
            incoming[connection.target_unit].append(connection)

        for unit_id, unit in units.items():
            operation = operation_for(unit)
            connected_inlets = {item.target_port for item in incoming[unit_id]}
            missing_inlets = set(operation.inlet_ports(unit)) - connected_inlets
            connected_outlets = {item.source_port for item in outgoing[unit_id]}
            missing_outlets = set(operation.outlet_ports(unit)) - connected_outlets
            if missing_inlets or missing_outlets:
                raise ValidationError(
                    "UNCONNECTED_PORT",
                    "Every material port must be connected in the first solver",
                    {
                        "unit_id": unit_id,
                        "missing_inlets": sorted(missing_inlets),
                        "missing_outlets": sorted(missing_outlets),
                    },
                )

        declared_components = set(component_ids)
        for unit in units.values():
            if unit.type != "source":
                continue
            state_data = unit.parameters.get("state")
            if not isinstance(state_data, dict):
                continue
            state = MaterialState.from_dict(state_data)
            unknown = set(state.mole_fractions) - declared_components
            if unknown:
                raise ValidationError(
                    "UNKNOWN_COMPONENT",
                    "Source composition uses undeclared components",
                    {"unit_id": unit.id, "component_ids": sorted(unknown)},
                )

        self._topological_order(units, project.flowsheet.connections)
        return units, incoming, outgoing

    def _topological_order(
        self,
        units: dict[str, UnitDefinition],
        connections: tuple[Connection, ...],
    ) -> list[str]:
        indegree = {unit_id: 0 for unit_id in units}
        adjacency = {unit_id: [] for unit_id in units}
        for connection in connections:
            indegree[connection.target_unit] += 1
            adjacency[connection.source_unit].append(connection.target_unit)

        ready = sorted(
            unit_id for unit_id, degree in indegree.items() if degree == 0
        )
        order: list[str] = []
        while ready:
            unit_id = ready.pop(0)
            order.append(unit_id)
            for downstream in sorted(adjacency[unit_id]):
                indegree[downstream] -= 1
                if indegree[downstream] == 0:
                    ready.append(downstream)
                    ready.sort()

        if len(order) != len(units):
            raise ValidationError(
                "RECYCLE_NOT_SUPPORTED",
                "The first solver supports acyclic flowsheets only",
                {"remaining_units": sorted(set(units) - set(order))},
            )
        return order

    def _energy_residuals(
        self,
        unit_id: str,
        inputs: dict[str, MaterialState],
        outputs: dict[str, MaterialState],
        calculations: dict[str, Any],
        thermo: IdealThermodynamicPackage,
    ) -> list[Residual]:
        if not inputs or not outputs or "energy_transfer" not in calculations:
            return []
        try:
            input_rate = sum(
                state.molar_flow * thermo.molar_enthalpy(state)
                for state in inputs.values()
            )
            output_rate = sum(
                state.molar_flow * thermo.molar_enthalpy(state)
                for state in outputs.values()
            )
        except ValidationError as error:
            if error.code in {
                "MISSING_TEMPERATURE",
                "MISSING_PROPERTY_DATA",
                "MISSING_HEAT_OF_VAPORIZATION",
            }:
                return []
            raise
        transfer = float(calculations["energy_transfer"]["value"])
        adjustment = float(calculations.get("energy_balance_adjustment", 0.0))
        return [
            _residual(
                unit_id,
                "energy",
                None,
                input_rate + transfer + adjustment,
                output_rate,
            )
        ]

    def _material_residuals(
        self,
        unit_id: str,
        inputs: dict[str, MaterialState],
        outputs: dict[str, MaterialState],
        component_generation: dict[str, float] | None = None,
    ) -> list[Residual]:
        if not inputs or not outputs:
            return []
        input_total = sum(state.molar_flow for state in inputs.values())
        output_total = sum(state.molar_flow for state in outputs.values())
        generation = component_generation or {}
        residuals = [_residual(
            unit_id,
            "total_molar_flow",
            None,
            input_total + sum(generation.values()),
            output_total,
        )]
        component_ids = set().union(
            *(state.mole_fractions for state in (*inputs.values(), *outputs.values()))
        )
        for component_id in sorted(component_ids):
            input_flow = sum(
                state.component_flows.get(component_id, 0.0)
                for state in inputs.values()
            )
            output_flow = sum(
                state.component_flows.get(component_id, 0.0)
                for state in outputs.values()
            )
            residuals.append(
                _residual(
                    unit_id,
                    "component_molar_flow",
                    component_id,
                    input_flow + generation.get(component_id, 0.0),
                    output_flow,
                )
            )
        return residuals


def _residual(
    unit_id: str,
    quantity: str,
    component_id: str | None,
    input_value: float,
    output_value: float,
) -> Residual:
    tolerance = TOLERANCE_POLICY[quantity]
    value = input_value - output_value
    scale = max(abs(input_value), abs(output_value), tolerance.absolute)
    normalized = abs(value) / scale
    passed = (
        abs(value) <= tolerance.absolute or normalized <= tolerance.relative
    )
    return Residual(
        unit_id=unit_id,
        quantity=quantity,
        component_id=component_id,
        value=value,
        normalized_value=normalized,
        passed=passed,
        tolerance=tolerance,
    )


def _ensure_unique(values: list[str], entity: str) -> None:
    duplicates = sorted(
        value for value in set(values) if values.count(value) > 1
    )
    if duplicates:
        raise ValidationError(
            "DUPLICATE_ID",
            f"{entity.capitalize()} IDs must be unique",
            {"entity": entity, "duplicates": duplicates},
        )
