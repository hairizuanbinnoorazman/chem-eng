"""Steady-state material and ideal-energy unit operations."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import exp, isclose, isfinite
from typing import Any, Protocol

from openplant.errors import DegreesOfFreedomError, ValidationError
from openplant.models import FRACTION_TOLERANCE, MaterialState, UnitDefinition
from openplant.thermo import IdealThermodynamicPackage
from openplant.phase_equilibrium import RaoultLawPackage
from openplant.units import (
    energy_per_mole_to_si,
    first_order_rate_to_si,
    power_to_si,
    pressure_to_si,
    temperature_to_si,
    volume_to_si,
    volumetric_flow_to_si,
)

IDEAL_GAS_CONSTANT = 8.31446261815324


@dataclass(frozen=True, slots=True)
class OperationWarning:
    code: str
    message: str
    context: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message, "context": self.context}


@dataclass(frozen=True, slots=True)
class OperationResult:
    outputs: dict[str, MaterialState]
    warnings: tuple[OperationWarning, ...] = ()
    calculations: dict[str, Any] = field(default_factory=dict)


class UnitOperation(Protocol):
    type_name: str

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]: ...

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]: ...

    def degrees_of_freedom(self, definition: UnitDefinition) -> int: ...

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
        thermo: IdealThermodynamicPackage,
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
        thermo: IdealThermodynamicPackage,
    ) -> OperationResult:
        if inputs:
            raise ValidationError(
                "UNEXPECTED_INPUT", "A source cannot have inlet streams", {"unit_id": definition.id}
            )
        state_data = definition.parameters.get("state")
        if not isinstance(state_data, dict):
            raise DegreesOfFreedomError(
                "UNDERSPECIFIED_SOURCE",
                "Source requires a material state",
                {"unit_id": definition.id, "missing": ["state"]},
            )
        state = MaterialState.from_dict(state_data)
        if (
            isinstance(thermo, RaoultLawPackage)
            and state.temperature is not None
            and state.pressure is not None
        ):
            try:
                state = thermo.equilibrium_state(state)
            except ValidationError as error:
                # Older/custom projects may use a phase model outside the
                # built-in Raoult package. Explicit phase remains the fallback
                # only when automatic property data are unavailable.
                if error.code not in {"MISSING_VAPOR_PRESSURE", "NO_SHARED_PROPERTY_RANGE"} or state.phase is None:
                    raise
        if state.temperature is not None and state.molar_enthalpy is None:
            try:
                state = state.with_thermodynamics(molar_enthalpy=thermo.molar_enthalpy(state))
            except ValidationError as error:
                if error.code not in {
                    "MISSING_PROPERTY_DATA",
                    "MISSING_HEAT_OF_VAPORIZATION",
                }:
                    raise
        return OperationResult(outputs={"out": state})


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
        thermo: IdealThermodynamicPackage,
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
        thermo: IdealThermodynamicPackage,
    ) -> OperationResult:
        ports = self.inlet_ports(definition)
        _require_ports(definition, inputs, ports)
        total_flow = sum(state.molar_flow for state in inputs.values())
        if total_flow <= 0:
            raise ValidationError(
                "ZERO_MIXER_FLOW", "Mixer total inlet flow must be greater than zero", {"unit_id": definition.id}
            )
        component_flows: dict[str, float] = {}
        for state in inputs.values():
            for component_id, flow in state.component_flows.items():
                component_flows[component_id] = component_flows.get(component_id, 0.0) + flow
        composition = {component_id: flow / total_flow for component_id, flow in component_flows.items()}
        pressure, pressure_warning = _consistent_intensive_property(
            definition.id, "pressure", [state.pressure for state in inputs.values()]
        )
        phase = _consistent_phase(list(inputs.values()))
        base = MaterialState(total_flow, composition, pressure=pressure, phase=phase)
        warnings = [warning for warning in (pressure_warning,) if warning is not None]
        calculations: dict[str, Any] = {}
        try:
            inlet_enthalpy_rate = sum(
                state.molar_flow * thermo.molar_enthalpy(state) for state in inputs.values()
            )
            outlet = thermo.state_at_enthalpy(base, inlet_enthalpy_rate / total_flow)
            calculations = _energy_calculation(thermo, outlet, 0.0, "adiabatic mixing")
        except ValidationError as error:
            if error.code not in {
                "MISSING_TEMPERATURE",
                "MISSING_PROPERTY_DATA",
                "MISSING_HEAT_OF_VAPORIZATION",
                "UNSUPPORTED_PHASE",
            }:
                raise
            temperature, temperature_warning = _consistent_intensive_property(
                definition.id, "temperature", [state.temperature for state in inputs.values()]
            )
            outlet = base.with_thermodynamics(temperature=temperature)
            if temperature_warning is not None:
                warnings.append(temperature_warning)
        return OperationResult(outputs={"out": outlet}, warnings=tuple(warnings), calculations=calculations)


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
        thermo: IdealThermodynamicPackage,
    ) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        ports = self.outlet_ports(definition)
        fractions_data = definition.parameters.get("split_fractions")
        if not isinstance(fractions_data, list):
            raise DegreesOfFreedomError(
                "UNDERSPECIFIED_SPLITTER",
                "Splitter requires split fractions",
                {"unit_id": definition.id, "required_independent_specifications": len(ports) - 1},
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
                {"unit_id": definition.id, "outlet_count": len(ports), "fraction_count": len(fractions_data)},
            )
        if any(fraction < 0 or fraction > 1 for fraction in fractions):
            raise ValidationError(
                "INVALID_SPLIT_FRACTION", "Split fractions must be between zero and one", {"unit_id": definition.id}
            )
        if not isclose(sum(fractions), 1.0, abs_tol=FRACTION_TOLERANCE):
            raise ValidationError(
                "SPLITS_NOT_NORMALIZED", "Split fractions must sum to one", {"unit_id": definition.id}
            )
        inlet = inputs["in"]
        return OperationResult(outputs={
            port: inlet.scaled(fraction) for port, fraction in zip(ports, fractions, strict=True)
        })


class HeaterOperation:
    type_name = "heater"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        specifications = sum(
            key in definition.parameters for key in ("outlet_temperature", "duty", "adiabatic")
        )
        return 0 if specifications == 1 else 1

    def solve(self, definition: UnitDefinition, inputs: dict[str, MaterialState], thermo: IdealThermodynamicPackage) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        inlet = inputs["in"]
        inlet_h = thermo.molar_enthalpy(inlet)
        pressure = _quantity_parameter(definition, "outlet_pressure", pressure_to_si, inlet.pressure)
        if "outlet_temperature" in definition.parameters:
            temperature = _quantity_parameter(definition, "outlet_temperature", temperature_to_si)
            outlet = inlet.with_thermodynamics(temperature=temperature, pressure=pressure, molar_enthalpy=None)
            outlet_h = thermo.mixture_heat_capacity(outlet) * (temperature - 298.15)
            outlet = outlet.with_thermodynamics(molar_enthalpy=outlet_h)
            duty = inlet.molar_flow * (outlet_h - inlet_h)
        elif "duty" in definition.parameters:
            duty = _quantity_parameter(definition, "duty", power_to_si)
            outlet = thermo.state_at_enthalpy(inlet, inlet_h + duty / inlet.molar_flow)
            outlet = outlet.with_thermodynamics(pressure=pressure)
        elif definition.parameters.get("adiabatic") is True:
            duty = 0.0
            outlet = inlet.with_thermodynamics(pressure=pressure, molar_enthalpy=inlet_h)
        else:
            raise DegreesOfFreedomError(
                "UNDERSPECIFIED_HEATER", "Heater needs exactly one energy specification", {"unit_id": definition.id}
            )
        return OperationResult(
            outputs={"out": outlet}, calculations=_energy_calculation(thermo, outlet, duty, "heat duty")
        )


class PumpOperation:
    type_name = "pump"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        return 0 if "outlet_pressure" in definition.parameters else 1

    def solve(self, definition: UnitDefinition, inputs: dict[str, MaterialState], thermo: IdealThermodynamicPackage) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        inlet = inputs["in"]
        if inlet.pressure is None:
            raise ValidationError("MISSING_PRESSURE", "Pump inlet pressure is required", {"unit_id": definition.id})
        outlet_pressure = _quantity_parameter(definition, "outlet_pressure", pressure_to_si)
        if outlet_pressure <= inlet.pressure:
            raise ValidationError("INVALID_PUMP_PRESSURE", "Pump outlet pressure must exceed inlet pressure", {"unit_id": definition.id})
        efficiency = float(definition.parameters.get("efficiency", 1.0))
        if efficiency <= 0 or efficiency > 1:
            raise ValidationError("INVALID_EFFICIENCY", "Pump efficiency must be in (0, 1]", {"unit_id": definition.id})
        specific_work = thermo.mixture_molar_volume(inlet) * (outlet_pressure - inlet.pressure) / efficiency
        inlet_h = thermo.molar_enthalpy(inlet)
        outlet = thermo.state_at_enthalpy(inlet, inlet_h + specific_work).with_thermodynamics(pressure=outlet_pressure)
        work = inlet.molar_flow * specific_work
        return OperationResult(
            outputs={"out": outlet}, calculations=_energy_calculation(thermo, outlet, work, "shaft work")
        )


class ValveOperation:
    type_name = "valve"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        return 0 if "outlet_pressure" in definition.parameters else 1

    def solve(self, definition: UnitDefinition, inputs: dict[str, MaterialState], thermo: IdealThermodynamicPackage) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        inlet = inputs["in"]
        outlet_pressure = _quantity_parameter(definition, "outlet_pressure", pressure_to_si)
        if inlet.pressure is not None and outlet_pressure >= inlet.pressure:
            raise ValidationError("INVALID_VALVE_PRESSURE", "Valve outlet pressure must be below inlet pressure", {"unit_id": definition.id})
        inlet_h = thermo.molar_enthalpy(inlet)
        outlet = thermo.state_at_enthalpy(inlet, inlet_h).with_thermodynamics(pressure=outlet_pressure)
        return OperationResult(
            outputs={"out": outlet}, calculations=_energy_calculation(thermo, outlet, 0.0, "isenthalpic throttling")
        )


class FirstOrderReactorOperation:
    """Constant-density, isothermal, single-reaction teaching model."""

    type_name = "reactor"
    model_name = "reactor"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("out",)

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        required = ("volume", "rate_constant", "reactant", "stoichiometry")
        return sum(name not in definition.parameters for name in required)

    def conversion(self, damkohler: float) -> float:
        raise NotImplementedError

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
        thermo: IdealThermodynamicPackage,
    ) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        inlet = inputs["in"]
        volume = _quantity_parameter(definition, "volume", volume_to_si)
        rate_constant = _quantity_parameter(
            definition, "rate_constant", first_order_rate_to_si
        )
        if volume <= 0 or rate_constant < 0:
            raise ValidationError(
                "INVALID_REACTOR_PARAMETER",
                "Reactor volume must be positive and rate constant non-negative",
                {"unit_id": definition.id},
            )

        reactant = definition.parameters.get("reactant")
        raw_stoichiometry = definition.parameters.get("stoichiometry")
        if not isinstance(reactant, str) or not reactant:
            raise ValidationError(
                "INVALID_REACTOR_PARAMETER", "reactant must be a component ID",
                {"unit_id": definition.id, "parameter": "reactant"},
            )
        if not isinstance(raw_stoichiometry, dict) or not raw_stoichiometry:
            raise ValidationError(
                "INVALID_REACTOR_PARAMETER", "stoichiometry must be a non-empty object",
                {"unit_id": definition.id, "parameter": "stoichiometry"},
            )
        stoichiometry: dict[str, float] = {}
        for component_id, coefficient in raw_stoichiometry.items():
            if (
                not isinstance(component_id, str)
                or not isinstance(coefficient, (int, float))
                or isinstance(coefficient, bool)
                or not isfinite(float(coefficient))
                or float(coefficient) == 0
            ):
                raise ValidationError(
                    "INVALID_STOICHIOMETRY",
                    "Stoichiometric coefficients must be finite, non-zero numbers",
                    {"unit_id": definition.id, "component_id": component_id},
                )
            thermo.properties_for(component_id)
            stoichiometry[component_id] = float(coefficient)
        if stoichiometry.get(reactant, 0.0) >= 0:
            raise ValidationError(
                "INVALID_STOICHIOMETRY",
                "The kinetic reactant must have a negative stoichiometric coefficient",
                {"unit_id": definition.id, "reactant": reactant},
            )

        if "volumetric_flow" in definition.parameters:
            volumetric_flow = _quantity_parameter(
                definition, "volumetric_flow", volumetric_flow_to_si
            )
            volumetric_flow_basis = "specified"
        elif inlet.phase in {"gas", "vapor"}:
            if inlet.temperature is None or inlet.pressure is None:
                raise ValidationError(
                    "MISSING_REACTOR_STATE",
                    "Gas-phase reactor flow inference requires temperature and pressure",
                    {"unit_id": definition.id, "missing": ["temperature", "pressure"]},
                )
            molar_volume = IDEAL_GAS_CONSTANT * inlet.temperature / inlet.pressure
            volumetric_flow = inlet.molar_flow * molar_volume
            volumetric_flow_basis = "ideal gas inlet state"
        else:
            volumetric_flow = inlet.molar_flow * thermo.mixture_molar_volume(inlet)
            volumetric_flow_basis = "incompressible-liquid inlet properties"
        if volumetric_flow <= 0:
            raise ValidationError(
                "ZERO_REACTOR_FLOW", "Reactor inlet volumetric flow must be positive",
                {"unit_id": definition.id},
            )
        residence_time = volume / volumetric_flow
        damkohler = rate_constant * residence_time
        conversion = self.conversion(damkohler)
        reactant_in = inlet.component_flows.get(reactant, 0.0)
        extent_rate = reactant_in * conversion / -stoichiometry[reactant]
        maximum_extent = min(
            inlet.component_flows.get(component_id, 0.0) / -coefficient
            for component_id, coefficient in stoichiometry.items()
            if coefficient < 0
        )
        if extent_rate > maximum_extent + 1e-12:
            raise ValidationError(
                "REACTANT_DEPLETION",
                "The kinetic reactant is not limiting at the calculated conversion",
                {"unit_id": definition.id, "extent_rate": extent_rate, "maximum_extent_rate": maximum_extent},
            )

        component_flows = dict(inlet.component_flows)
        component_generation: dict[str, float] = {}
        for component_id, coefficient in stoichiometry.items():
            generation = coefficient * extent_rate
            component_generation[component_id] = generation
            component_flows[component_id] = component_flows.get(component_id, 0.0) + generation
        component_flows = {
            component_id: max(0.0, flow)
            for component_id, flow in component_flows.items()
        }
        outlet_flow = sum(component_flows.values())
        if outlet_flow <= 0:
            raise ValidationError(
                "ZERO_REACTOR_OUTLET", "Reaction leaves no outlet material",
                {"unit_id": definition.id},
            )
        outlet = MaterialState(
            molar_flow=outlet_flow,
            mole_fractions={
                component_id: flow / outlet_flow
                for component_id, flow in component_flows.items()
            },
            temperature=inlet.temperature,
            pressure=inlet.pressure,
            phase=inlet.phase,
        )
        calculations: dict[str, Any] = {
            "model": self.model_name,
            "assumptions": [
                "steady state",
                "single irreversible first-order reaction",
                "constant density and volumetric flow",
                "isothermal",
            ],
            "residence_time": {"value": residence_time, "unit": "s"},
            "volumetric_flow": {"value": volumetric_flow, "unit": "m3/s"},
            "volumetric_flow_basis": volumetric_flow_basis,
            "damkohler_number": damkohler,
            "conversion": conversion,
            "extent_rate": {"value": extent_rate, "unit": "mol/s"},
            "component_generation": component_generation,
            "total_molar_generation": sum(component_generation.values()),
        }
        try:
            inlet_h_rate = inlet.molar_flow * thermo.molar_enthalpy(inlet)
            outlet_h = thermo.molar_enthalpy(outlet)
            outlet = outlet.with_thermodynamics(molar_enthalpy=outlet_h)
            sensible_duty = outlet_flow * outlet_h - inlet_h_rate
            heat_of_reaction_rate = 0.0
            if "heat_of_reaction" in definition.parameters:
                heat_of_reaction = _quantity_parameter(
                    definition, "heat_of_reaction", energy_per_mole_to_si
                )
                heat_of_reaction_rate = extent_rate * heat_of_reaction
                calculations["heat_of_reaction"] = {
                    "value": heat_of_reaction,
                    "unit": "J/mol-reaction",
                }
                calculations["heat_of_reaction_rate"] = {
                    "value": heat_of_reaction_rate,
                    "unit": "W",
                }
                calculations["energy_balance_adjustment"] = -heat_of_reaction_rate
            calculations.update(
                _energy_calculation(
                    thermo,
                    outlet,
                    sensible_duty + heat_of_reaction_rate,
                    (
                        "isothermal reactor duty with specified heat of reaction"
                        if "heat_of_reaction" in definition.parameters
                        else "isothermal sensible duty; heat of reaction not specified"
                    ),
                )
            )
        except ValidationError as error:
            if error.code not in {
                "MISSING_TEMPERATURE",
                "MISSING_PROPERTY_DATA",
                "MISSING_HEAT_OF_VAPORIZATION",
                "UNSUPPORTED_PHASE",
            }:
                raise
        return OperationResult(outputs={"out": outlet}, calculations=calculations)


class CstrOperation(FirstOrderReactorOperation):
    type_name = "cstr"
    model_name = "continuous stirred-tank reactor"

    def conversion(self, damkohler: float) -> float:
        return damkohler / (1.0 + damkohler)


class PfrOperation(FirstOrderReactorOperation):
    type_name = "pfr"
    model_name = "plug-flow reactor"

    def conversion(self, damkohler: float) -> float:
        return 1.0 - exp(-damkohler)



class FlashSeparatorOperation:
    type_name = "flash"

    def inlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("in",)

    def outlet_ports(self, definition: UnitDefinition) -> tuple[str, ...]:
        return ("vapor", "liquid")

    def degrees_of_freedom(self, definition: UnitDefinition) -> int:
        if "outlet_pressure" not in definition.parameters:
            return 1
        specifications = sum(
            key in definition.parameters
            for key in ("outlet_temperature", "duty", "adiabatic")
        )
        return 0 if specifications == 1 else 1

    def solve(
        self,
        definition: UnitDefinition,
        inputs: dict[str, MaterialState],
        thermo: IdealThermodynamicPackage,
    ) -> OperationResult:
        _require_ports(definition, inputs, ("in",))
        if not isinstance(thermo, RaoultLawPackage):
            raise ValidationError(
                "FLASH_PACKAGE_REQUIRED",
                "Flash separator requires a phase-equilibrium package",
                {"unit_id": definition.id},
            )
        feed = inputs["in"]
        pressure = _quantity_parameter(definition, "outlet_pressure", pressure_to_si)
        duty = 0.0
        if "outlet_temperature" in definition.parameters:
            temperature = _quantity_parameter(
                definition, "outlet_temperature", temperature_to_si
            )
            flash = thermo.tp_flash(feed, temperature, pressure)
            inlet_h = thermo.molar_enthalpy(feed)
            outlet_h = (
                flash.vapor_fraction * (flash.vapor.molar_enthalpy or 0.0)
                + (1.0 - flash.vapor_fraction)
                * (flash.liquid.molar_enthalpy or 0.0)
            )
            duty = feed.molar_flow * (outlet_h - inlet_h)
            specification = "TP flash"
        else:
            if "duty" in definition.parameters:
                duty = _quantity_parameter(definition, "duty", power_to_si)
                specification = "PH flash with specified duty"
            elif definition.parameters.get("adiabatic") is True:
                specification = "adiabatic PH flash"
            else:
                raise DegreesOfFreedomError(
                    "UNDERSPECIFIED_FLASH",
                    "Flash requires temperature, duty, or adiabatic specification",
                    {"unit_id": definition.id},
                )
            target_h = thermo.molar_enthalpy(feed) + duty / feed.molar_flow
            flash = thermo.ph_flash(feed, pressure, target_h)
        calculations = _energy_calculation(
            thermo, flash.liquid, duty, specification
        )
        calculations["vapor_fraction"] = flash.vapor_fraction
        calculations["convergence"] = flash.report.to_dict()
        return OperationResult(
            outputs={"vapor": flash.vapor, "liquid": flash.liquid},
            calculations=calculations,
        )

OPERATIONS: dict[str, UnitOperation] = {
    operation.type_name: operation
    for operation in (
        SourceOperation(), SinkOperation(), MixerOperation(), SplitterOperation(),
        HeaterOperation(), PumpOperation(), ValveOperation(),
        CstrOperation(), PfrOperation(),
        FlashSeparatorOperation(),
    )
}


def operation_for(definition: UnitDefinition) -> UnitOperation:
    try:
        return OPERATIONS[definition.type]
    except KeyError as exc:
        raise ValidationError(
            "UNKNOWN_UNIT_TYPE", f"Unsupported unit operation type {definition.type!r}",
            {"unit_id": definition.id, "unit_type": definition.type},
        ) from exc


def _energy_calculation(
    thermo: IdealThermodynamicPackage, state: MaterialState, transfer: float, specification: str
) -> dict[str, Any]:
    return {
        "energy_transfer": {"value": transfer, "unit": "W", "positive_direction": "into material"},
        "specification": specification,
        "property_method": thermo.provenance_for(state),
    }


def _require_ports(definition: UnitDefinition, inputs: dict[str, MaterialState], required: tuple[str, ...]) -> None:
    missing = sorted(set(required) - set(inputs))
    extra = sorted(set(inputs) - set(required))
    if missing or extra:
        raise ValidationError(
            "INVALID_UNIT_INPUTS", "Unit inlet streams do not match its ports",
            {"unit_id": definition.id, "missing": missing, "extra": extra},
        )


def _positive_int_parameter(definition: UnitDefinition, name: str, minimum: int) -> int:
    value = definition.parameters.get(name)
    if not isinstance(value, int) or isinstance(value, bool) or value < minimum:
        raise ValidationError(
            "INVALID_UNIT_PARAMETER", f"{name} must be an integer greater than or equal to {minimum}",
            {"unit_id": definition.id, "parameter": name, "value": value},
        )
    return value


def _quantity_parameter(
    definition: UnitDefinition, name: str, converter: Any, default: float | None = None
) -> float:
    value = definition.parameters.get(name)
    if value is None:
        if default is not None:
            return default
        raise DegreesOfFreedomError(
            "MISSING_SPECIFICATION", f"{name} is required", {"unit_id": definition.id, "parameter": name}
        )
    if not isinstance(value, dict):
        raise ValidationError("INVALID_UNIT_PARAMETER", f"{name} must be a quantity object", {"unit_id": definition.id})
    number = value.get("value")
    unit = value.get("unit")
    if not isinstance(number, (int, float)) or isinstance(number, bool) or not isinstance(unit, str):
        raise ValidationError("INVALID_UNIT_PARAMETER", f"{name} needs numeric value and unit", {"unit_id": definition.id})
    return converter(float(number), unit)


def _consistent_phase(states: list[MaterialState]) -> str | None:
    phases = {state.phase for state in states}
    return phases.pop() if len(phases) == 1 else None


def _consistent_intensive_property(
    unit_id: str, property_name: str, values: list[float | None]
) -> tuple[float | None, OperationWarning | None]:
    known = [value for value in values if value is not None]
    if len(known) != len(values):
        return None, None
    reference = known[0]
    if all(isclose(value, reference, rel_tol=1e-10, abs_tol=1e-10) for value in known):
        return reference, None
    return None, OperationWarning(
        code="INTENSIVE_PROPERTY_NOT_CALCULATED",
        message=(f"Mixer inlet {property_name} values differ; the outlet {property_name} requires an energy/property model"),
        context={"unit_id": unit_id, "property": property_name, "values": known},
    )
