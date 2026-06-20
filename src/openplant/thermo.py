"""Ideal-phase thermodynamic properties with explicit provenance.

The built-in catalog is deliberately small and intended for introductory
energy-balance examples. Values are constant heat-capacity teaching data, not
design-grade correlations.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite
from typing import Iterable

from openplant.errors import ValidationError
from openplant.models import ChemicalComponent, MaterialState

REFERENCE_TEMPERATURE = 298.15


@dataclass(frozen=True, slots=True)
class PropertyProvenance:
    method: str
    source: str
    license: str
    valid_temperature_range: tuple[float, float]

    def to_dict(self) -> dict[str, object]:
        return {
            "method": self.method,
            "source": self.source,
            "license": self.license,
            "valid_temperature_range": list(self.valid_temperature_range),
        }


@dataclass(frozen=True, slots=True)
class IdealComponentProperties:
    molecular_weight: float
    liquid_heat_capacity: float
    gas_heat_capacity: float
    liquid_molar_volume: float
    provenance: PropertyProvenance


_TEACHING_SOURCE = PropertyProvenance(
    method="constant ideal-phase heat capacity",
    source="OpenPlant curated educational constants; rounded public reference values",
    license="CC0-compatible factual data; OpenPlant compilation under MIT",
    valid_temperature_range=(273.15, 500.0),
)

# Molecular weight [kg/mol], Cp [J/(mol K)], liquid molar volume [m3/mol].
BUILTIN_PROPERTIES: dict[str, IdealComponentProperties] = {
    "water": IdealComponentProperties(0.01801528, 75.3, 33.6, 18.07e-6, _TEACHING_SOURCE),
    "methanol": IdealComponentProperties(0.03204186, 81.1, 43.9, 40.7e-6, _TEACHING_SOURCE),
    "ethanol": IdealComponentProperties(0.04606844, 112.4, 65.4, 58.7e-6, _TEACHING_SOURCE),
    "acetone": IdealComponentProperties(0.058080, 125.0, 75.0, 74.0e-6, _TEACHING_SOURCE),
    "benzene": IdealComponentProperties(0.07811184, 136.1, 82.4, 89.4e-6, _TEACHING_SOURCE),
    "toluene": IdealComponentProperties(0.09213842, 156.0, 103.7, 106.8e-6, _TEACHING_SOURCE),
    "methane": IdealComponentProperties(0.01604246, 55.0, 35.7, 37.8e-6, _TEACHING_SOURCE),
    "ethane": IdealComponentProperties(0.03006904, 68.0, 52.5, 55.0e-6, _TEACHING_SOURCE),
    "propane": IdealComponentProperties(0.04409562, 97.5, 73.6, 75.0e-6, _TEACHING_SOURCE),
    "n-butane": IdealComponentProperties(0.0581222, 125.0, 98.5, 96.0e-6, _TEACHING_SOURCE),
    "nitrogen": IdealComponentProperties(0.0280134, 58.0, 29.1, 34.7e-6, _TEACHING_SOURCE),
    "oxygen": IdealComponentProperties(0.0319988, 54.0, 29.4, 28.0e-6, _TEACHING_SOURCE),
    "carbon-dioxide": IdealComponentProperties(0.0440095, 80.0, 37.1, 40.0e-6, _TEACHING_SOURCE),
}


class IdealThermodynamicPackage:
    """Constant-Cp ideal gas/incompressible-liquid property package."""

    name = "openplant.ideal-v1"

    def __init__(self, components: Iterable[ChemicalComponent]) -> None:
        self._components = {component.id: component for component in components}

    def properties_for(self, component_id: str) -> IdealComponentProperties:
        component = self._components.get(component_id)
        builtin = BUILTIN_PROPERTIES.get(component_id)
        if component is None:
            raise ValidationError(
                "UNKNOWN_COMPONENT", "Component is not declared", {"component_id": component_id}
            )
        if component.ideal_properties is not None:
            values = component.ideal_properties
            return IdealComponentProperties(
                molecular_weight=float(values["molecular_weight"]),
                liquid_heat_capacity=float(values["liquid_heat_capacity"]),
                gas_heat_capacity=float(values["gas_heat_capacity"]),
                liquid_molar_volume=float(values["liquid_molar_volume"]),
                provenance=PropertyProvenance(
                    method=str(values.get("method", "user-supplied constant properties")),
                    source=str(values.get("source", "project file")),
                    license=str(values.get("license", "user-supplied")),
                    valid_temperature_range=tuple(values.get("valid_temperature_range", (1.0, 5000.0))),
                ),
            )
        if builtin is None:
            raise ValidationError(
                "MISSING_PROPERTY_DATA",
                "Ideal property data is unavailable for this component",
                {"component_id": component_id},
            )
        return builtin

    def mixture_heat_capacity(self, state: MaterialState) -> float:
        phase = state.phase or "liquid"
        if phase not in {"liquid", "gas", "vapor"}:
            raise ValidationError(
                "UNSUPPORTED_PHASE", "Ideal package supports liquid or gas phases", {"phase": phase}
            )
        total = 0.0
        for component_id, fraction in state.mole_fractions.items():
            props = self.properties_for(component_id)
            total += fraction * (
                props.liquid_heat_capacity if phase == "liquid" else props.gas_heat_capacity
            )
        return total

    def molar_enthalpy(self, state: MaterialState) -> float:
        if state.molar_enthalpy is not None:
            return state.molar_enthalpy
        if state.temperature is None:
            raise ValidationError(
                "MISSING_TEMPERATURE", "Enthalpy calculation requires temperature", {}
            )
        return self.mixture_heat_capacity(state) * (state.temperature - REFERENCE_TEMPERATURE)

    def state_at_enthalpy(self, state: MaterialState, molar_enthalpy: float) -> MaterialState:
        cp = self.mixture_heat_capacity(state)
        temperature = REFERENCE_TEMPERATURE + molar_enthalpy / cp
        if not isfinite(temperature) or temperature <= 0:
            raise ValidationError(
                "INVALID_CALCULATED_TEMPERATURE",
                "Energy specification produces a non-physical temperature",
                {"temperature": temperature},
            )
        return state.with_thermodynamics(temperature=temperature, molar_enthalpy=molar_enthalpy)

    def mixture_molar_volume(self, state: MaterialState) -> float:
        return sum(
            fraction * self.properties_for(component_id).liquid_molar_volume
            for component_id, fraction in state.mole_fractions.items()
        )

    def provenance_for(self, state: MaterialState) -> dict[str, object]:
        return {
            "package": self.name,
            "reference_temperature": REFERENCE_TEMPERATURE,
            "components": {
                component_id: self.properties_for(component_id).provenance.to_dict()
                for component_id in state.mole_fractions
            },
        }
