"""Versioned domain models for the material-balance kernel."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isclose, isfinite
from typing import Any

from openplant.errors import ValidationError
from openplant.units import energy_per_mole_to_si, molar_flow_to_si, pressure_to_si, temperature_to_si

SCHEMA_VERSION = "1.0"
FRACTION_TOLERANCE = 1e-10


@dataclass(frozen=True, slots=True)
class ChemicalComponent:
    id: str
    name: str
    formula: str | None = None
    inchi_key: str | None = None
    cas_number: str | None = None
    ideal_properties: dict[str, Any] | None = None

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ChemicalComponent:
        component_id = _required_string(data, "id")
        name = _required_string(data, "name")
        return cls(
            id=component_id,
            name=name,
            formula=_optional_string(data, "formula"),
            inchi_key=_optional_string(data, "inchi_key"),
            cas_number=_optional_string(data, "cas_number"),
            ideal_properties=_optional_mapping(data, "ideal_properties"),
        )

    def to_dict(self) -> dict[str, Any]:
        return _without_none(
            {
                "id": self.id,
                "name": self.name,
                "formula": self.formula,
                "inchi_key": self.inchi_key,
                "cas_number": self.cas_number,
                "ideal_properties": self.ideal_properties,
            }
        )


@dataclass(frozen=True, slots=True)
class MaterialState:
    """A molar stream state stored in SI units."""

    molar_flow: float
    mole_fractions: dict[str, float]
    temperature: float | None = None
    pressure: float | None = None
    phase: str | None = None
    vapor_fraction: float | None = None
    molar_enthalpy: float | None = None

    def __post_init__(self) -> None:
        if not isfinite(self.molar_flow) or self.molar_flow < 0:
            raise ValidationError(
                "INVALID_FLOW",
                "Molar flow must be finite and non-negative",
                {"molar_flow": self.molar_flow},
            )
        if not self.mole_fractions:
            raise ValidationError(
                "EMPTY_COMPOSITION", "A material state needs at least one component"
            )
        for component_id, fraction in self.mole_fractions.items():
            if not component_id or not isfinite(fraction) or fraction < 0:
                raise ValidationError(
                    "INVALID_COMPOSITION",
                    "Mole fractions must be finite and non-negative",
                    {"component_id": component_id, "fraction": fraction},
                )
        total = sum(self.mole_fractions.values())
        if not isclose(total, 1.0, abs_tol=FRACTION_TOLERANCE):
            raise ValidationError(
                "COMPOSITION_NOT_NORMALIZED",
                "Mole fractions must sum to one",
                {"sum": total, "tolerance": FRACTION_TOLERANCE},
            )
        if self.temperature is not None and (
            not isfinite(self.temperature) or self.temperature <= 0
        ):
            raise ValidationError(
                "INVALID_TEMPERATURE",
                "Temperature must be finite and greater than zero kelvin",
                {"temperature": self.temperature},
            )
        if self.pressure is not None and (
            not isfinite(self.pressure) or self.pressure <= 0
        ):
            raise ValidationError(
                "INVALID_PRESSURE",
                "Pressure must be finite and greater than zero pascal",
                {"pressure": self.pressure},
            )
        if self.phase not in {None, "liquid", "gas", "vapor", "two-phase"}:
            raise ValidationError(
                "INVALID_PHASE", "Unsupported phase label", {"phase": self.phase}
            )
        if self.vapor_fraction is not None and (
            not isfinite(self.vapor_fraction)
            or self.vapor_fraction < 0
            or self.vapor_fraction > 1
        ):
            raise ValidationError(
                "INVALID_VAPOR_FRACTION",
                "Vapor fraction must be between zero and one",
                {"vapor_fraction": self.vapor_fraction},
            )
        if self.molar_enthalpy is not None and not isfinite(self.molar_enthalpy):
            raise ValidationError(
                "INVALID_ENTHALPY",
                "Molar enthalpy must be finite",
                {"molar_enthalpy": self.molar_enthalpy},
            )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> MaterialState:
        flow_data = _required_mapping(data, "molar_flow")
        composition = _required_mapping(data, "mole_fractions")
        temperature = _optional_quantity(data, "temperature", temperature_to_si)
        pressure = _optional_quantity(data, "pressure", pressure_to_si)
        return cls(
            molar_flow=molar_flow_to_si(
                _required_number(flow_data, "value"),
                _required_string(flow_data, "unit"),
            ),
            mole_fractions={
                str(component_id): float(value)
                for component_id, value in composition.items()
            },
            temperature=temperature,
            pressure=pressure,
            phase=_optional_string(data, "phase"),
            vapor_fraction=_optional_number(data, "vapor_fraction"),
            molar_enthalpy=_optional_quantity(
                data, "molar_enthalpy", energy_per_mole_to_si
            ),
        )

    @property
    def component_flows(self) -> dict[str, float]:
        return {
            component_id: self.molar_flow * fraction
            for component_id, fraction in self.mole_fractions.items()
        }

    def scaled(self, factor: float) -> MaterialState:
        return MaterialState(
            molar_flow=self.molar_flow * factor,
            mole_fractions=dict(self.mole_fractions),
            temperature=self.temperature,
            pressure=self.pressure,
            phase=self.phase,
            vapor_fraction=self.vapor_fraction,
            molar_enthalpy=self.molar_enthalpy,
        )

    def with_thermodynamics(
        self,
        *,
        temperature: float | None = None,
        pressure: float | None = None,
        phase: str | None = None,
        vapor_fraction: float | None = None,
        molar_enthalpy: float | None = None,
    ) -> MaterialState:
        return MaterialState(
            molar_flow=self.molar_flow,
            mole_fractions=dict(self.mole_fractions),
            temperature=self.temperature if temperature is None else temperature,
            pressure=self.pressure if pressure is None else pressure,
            phase=self.phase if phase is None else phase,
            vapor_fraction=(
                self.vapor_fraction if vapor_fraction is None else vapor_fraction
            ),
            molar_enthalpy=(
                self.molar_enthalpy if molar_enthalpy is None else molar_enthalpy
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "molar_flow": {"value": self.molar_flow, "unit": "mol/s"},
            "mole_fractions": dict(sorted(self.mole_fractions.items())),
        }
        if self.temperature is not None:
            result["temperature"] = {"value": self.temperature, "unit": "K"}
        if self.pressure is not None:
            result["pressure"] = {"value": self.pressure, "unit": "Pa"}
        if self.phase is not None:
            result["phase"] = self.phase
        if self.vapor_fraction is not None:
            result["vapor_fraction"] = self.vapor_fraction
        if self.molar_enthalpy is not None:
            result["molar_enthalpy"] = {
                "value": self.molar_enthalpy, "unit": "J/mol"
            }
        return result


@dataclass(frozen=True, slots=True)
class UnitDefinition:
    id: str
    type: str
    parameters: dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> UnitDefinition:
        parameters = data.get("parameters", {})
        if not isinstance(parameters, dict):
            raise ValidationError(
                "INVALID_PARAMETERS", "Unit parameters must be an object"
            )
        return cls(
            id=_required_string(data, "id"),
            type=_required_string(data, "type"),
            parameters=parameters,
        )

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "type": self.type, "parameters": self.parameters}


@dataclass(frozen=True, slots=True)
class Connection:
    id: str
    source_unit: str
    source_port: str
    target_unit: str
    target_port: str

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Connection:
        source = _required_mapping(data, "source")
        target = _required_mapping(data, "target")
        return cls(
            id=_required_string(data, "id"),
            source_unit=_required_string(source, "unit"),
            source_port=_required_string(source, "port"),
            target_unit=_required_string(target, "unit"),
            target_port=_required_string(target, "port"),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "source": {"unit": self.source_unit, "port": self.source_port},
            "target": {"unit": self.target_unit, "port": self.target_port},
        }


@dataclass(frozen=True, slots=True)
class Flowsheet:
    units: tuple[UnitDefinition, ...]
    connections: tuple[Connection, ...]

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Flowsheet:
        units_data = _required_list(data, "units")
        connections_data = _required_list(data, "connections")
        return cls(
            units=tuple(UnitDefinition.from_dict(item) for item in units_data),
            connections=tuple(
                Connection.from_dict(item) for item in connections_data
            ),
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "units": [unit.to_dict() for unit in self.units],
            "connections": [
                connection.to_dict() for connection in self.connections
            ],
        }


@dataclass(frozen=True, slots=True)
class Project:
    name: str
    components: tuple[ChemicalComponent, ...]
    flowsheet: Flowsheet
    schema_version: str = SCHEMA_VERSION

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Project:
        schema_version = _required_string(data, "schema_version")
        if schema_version != SCHEMA_VERSION:
            raise ValidationError(
                "UNSUPPORTED_SCHEMA_VERSION",
                f"Expected schema version {SCHEMA_VERSION}",
                {"received": schema_version, "supported": [SCHEMA_VERSION]},
            )
        components_data = _required_list(data, "components")
        return cls(
            name=_required_string(data, "name"),
            components=tuple(
                ChemicalComponent.from_dict(item) for item in components_data
            ),
            flowsheet=Flowsheet.from_dict(_required_mapping(data, "flowsheet")),
            schema_version=schema_version,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "name": self.name,
            "components": [
                component.to_dict() for component in self.components
            ],
            "flowsheet": self.flowsheet.to_dict(),
        }


def _required_mapping(data: dict[str, Any], key: str) -> dict[str, Any]:
    value = data.get(key)
    if not isinstance(value, dict):
        raise ValidationError(
            "INVALID_FIELD", f"{key!r} must be an object", {"field": key}
        )
    return value


def _optional_mapping(data: dict[str, Any], key: str) -> dict[str, Any] | None:
    value = data.get(key)
    if value is None:
        return None
    return _required_mapping(data, key)


def _required_list(data: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = data.get(key)
    if not isinstance(value, list) or not all(
        isinstance(item, dict) for item in value
    ):
        raise ValidationError(
            "INVALID_FIELD",
            f"{key!r} must be an array of objects",
            {"field": key},
        )
    return value


def _required_string(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            "INVALID_FIELD",
            f"{key!r} must be a non-empty string",
            {"field": key},
        )
    return value


def _optional_string(data: dict[str, Any], key: str) -> str | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ValidationError(
            "INVALID_FIELD",
            f"{key!r} must be a non-empty string when provided",
            {"field": key},
        )
    return value


def _required_number(data: dict[str, Any], key: str) -> float:
    value = data.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValidationError(
            "INVALID_FIELD", f"{key!r} must be a number", {"field": key}
        )
    return float(value)


def _optional_number(data: dict[str, Any], key: str) -> float | None:
    value = data.get(key)
    if value is None:
        return None
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        raise ValidationError(
            "INVALID_FIELD", f"{key!r} must be a number", {"field": key}
        )
    return float(value)


def _optional_quantity(
    data: dict[str, Any],
    key: str,
    converter: Any,
) -> float | None:
    value = data.get(key)
    if value is None:
        return None
    quantity = _required_mapping(data, key)
    return converter(
        _required_number(quantity, "value"),
        _required_string(quantity, "unit"),
    )


def _without_none(data: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in data.items() if value is not None}

