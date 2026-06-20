"""Material-balance unit operation implementations."""

from __future__ import annotations

from dataclasses import dataclass
from math import isclose
from typing import Any, Protocol

from openplant.errors import DegreesOfFreedomError, ValidationError
from openplant.models import FRACTION_TOLERANCE, MaterialState, UnitDefinition


@dataclass(frozen=True, slots=True)
class OperationWarning:
    code: str
    message: str
    context: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "message": self.message,
            "context": self.context,
        }


@dataclass(frozen=True, slots=True)
class OperationResult:
    outputs: dict[str, MaterialState]
    warnings: tuple[OperationWarning, ...] = ()


class UnitOperation(Protocol):
    type_name: str

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]: ...

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]: ...

    def degrees_of_freedom(self, definition: UnitDefinition) -> int: ...

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
    ) -> OperationResult: ...


class SourceOperation:
    type_name = "source"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ()

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        return 0 if "state" in definition.parameters else 1

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
    ) -> OperationResult:
        if inputs:
            raise ValidationError(
                "UNEXPECTED_INPUT",
                "A source cannot have inlet streams",
                {"unit_id": definition.id},
            )
        state_data = definition.parameters.get("state")
        if not isinstance(state_data, dict):
            raise DegreesOfFreedomError(
                "UNDERSPECIFIED_SOURCE",
                "Source requires a material state",
                {"unit_id": definition.id, "missing": ["state"]},
            )
        return OperationResult(outputs={"out": MaterialState.from_dict(state_data)})


class SinkOperation:
    type_name = "sink"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ()

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        return 0

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
    ) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        return OperationResult(outputs={})


class MixerOperation:
    type_name = "mixer"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        count = _positive_int_parameter(definition, "inlet_count", minimum=2)
        return tuple(f"in_{index + 1}" for index in range(count))

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        return 0

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
    ) -> OperationResult:
        ports = self.inlet_ports(definition)
        _require_ports(definition, inputs, ports)
        total_flow = sum(state.molar_flow for state in inputs.values())
        if total_flow <= 0:
            raise ValidationError(
                "ZERO_MIXER_FLOW",
                "Mixer total inlet flow must be greater than zero",
                {"unit_id": definition.id},
            )

        component_flows: dict[str, float] = {}
        for state in inputs.values():
            for component_id, flow in state.component_flows.items():
                component_flows[component_id] = (
                    component_flows.get(component_id, 0.0) + flow
                )
        composition = {
            component_id: flow / total_flow
            for component_id, flow in component_flows.items()
        }

        temperature, temperature_warning = _consistent_intensive_property(
            definition.id,
            "temperature",
            [state.temperature for state in inputs.values()],
        )
        pressure, pressure_warning = _consistent_intensive_property(
            definition.id,
            "pressure",
            [state.pressure for state in inputs.values()],
        )
        warnings = tuple(
            warning
            for warning in (temperature_warning, pressure_warning)
            if warning is not None
        )
        return OperationResult(
            outputs={
                "out": MaterialState(
                    molar_flow=total_flow,
                    mole_fractions=composition,
                    temperature=temperature,
                    pressure=pressure,
                )
            },
            warnings=warnings,
        )


class SplitterOperation:
    type_name = "splitter"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        count = _positive_int_parameter(definition, "outlet_count", minimum=2)
        return tuple(f"out_{index + 1}" for index in range(count))

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        count = _positive_int_parameter(definition, "outlet_count", minimum=2)
        fractions = definition.parameters.get("split_fractions")
        if not isinstance(fractions, list):
            return count - 1
        return max((count - 1) - len(fractions), 0)

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
    ) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        ports = self.outlet_ports(definition)
        fractions_data = definition.parameters.get("split_fractions")
        if not isinstance(fractions_data, list):
            raise DegreesOfFreedomError(
                "UNDERSPECIFIED_SPLITTER",
                "Splitter requires split fractions",
                {
                    "unit_id": definition.id,
                    "required_independent_specifications": len(ports) - 1,
                },
            )
        if len(fractions_data) == len(ports) - 1:
            fractions = [float(value) for value in fractions_data]
            fractions.append(1.0 - sum(fractions))
        elif len(fractions_data) == len(ports):
            fractions = [float(value) for value in fractions_data]
        else:
            raise ValidationError(
                "INVALID_SPLIT_COUNT",
                "Provide one fraction per outlet, or all but the final fraction",
                {
                    "unit_id": definition.id,
                    "outlet_count": len(ports),
                    "fraction_count": len(fractions_data),
                },
            )
        if any(fraction < 0 or fraction > 1 for fraction in fractions):
            raise ValidationError(
                "INVALID_SPLIT_FRACTION",
                "Split fractions must be between zero and one",
                {"unit_id": definition.id, "fractions": fractions},
            )
        if not isclose(
            sum(fractions), 1.0, abs_tol=FRACTION_TOLERANCE
        ):
            raise ValidationError(
                "SPLITS_NOT_NORMALIZED",
                "Split fractions must sum to one",
                {"unit_id": definition.id, "sum": sum(fractions)},
            )
        inlet = inputs["in"]
        return OperationResult(
            outputs={
                port: inlet.scaled(fraction)
                for port, fraction in zip(ports, fractions, strict=True)
            }
        )


OPERATIONS: dict[str, UnitOperation] = {
    operation.type_name: operation
    for operation in (
        SourceOperation(),
        SinkOperation(),
        MixerOperation(),
        SplitterOperation(),
    )
}


def operation_for(definition: UnitDefinition) -> UnitOperation:
    try:
        return OPERATIONS[definition.type]
    except KeyError as exc:
        raise ValidationError(
            "UNKNOWN_UNIT_TYPE",
            f"Unsupported unit operation type {definition.type!r}",
            {"unit_id": definition.id, "unit_type": definition.type},
        ) from exc


def _require_ports(
    definition: UnitDefinition,
    inputs: dict[str, MaterialState],
    required: tuple[str, ...],
) -> None:
    missing = sorted(set(required) - set(inputs))
    extra = sorted(set(inputs) - set(required))
    if missing or extra:
        raise ValidationError(
            "INVALID_UNIT_INPUTS",
            "Unit inlet streams do not match its ports",
            {"unit_id": definition.id, "missing": missing, "extra": extra},
        )


def _positive_int_parameter(
    definition: UnitDefinition, name: str, minimum: int
) -> int:
    value = definition.parameters.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValidationError(
            "INVALID_UNIT_PARAMETER",
            f"{name} must be an integer greater than or equal to {minimum}",
            {"unit_id": definition.id, "parameter": name, "value": value},
        )
    return value


def _consistent_intensive_property(
    unit_id: str,
    property_name: str,
    values: list[float | None],
) -> tuple[float | None, OperationWarning | None]:
    known = [value for value in values if value is not None]
    if len(known) != len(values):
        return None, None
    reference = known[0]
    if all(isclose(value, reference, rel_tol=1e-10, abs_tol=1e-10) for value in known):
        return reference, None
    return (
        None,
        OperationWarning(
            code="INTENSIVE_PROPERTY_NOT_CALCULATED",
            message=(
                f"Mixer inlet {property_name} values differ; the outlet "
                f"{property_name} requires an energy/property model"
            ),
            context={"unit_id": unit_id, "property": property_name, "values": known},
        ),
    )

