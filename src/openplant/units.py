"""Small explicit unit-conversion boundary for the dependency-free kernel.

The engine stores molar flow in mol/s, temperature in K, and pressure in Pa.
This module intentionally supports only the quantities used by the first slice.
Pint can replace this adapter without changing the domain model.
"""

from __future__ import annotations

from openplant.errors import ValidationError

_FLOW_FACTORS = {
    "mol/s": 1.0,
    "mol/min": 1.0 / 60.0,
    "kmol/s": 1000.0,
    "kmol/h": 1000.0 / 3600.0,
}

_PRESSURE_FACTORS = {
    "Pa": 1.0,
    "kPa": 1000.0,
    "bar": 100_000.0,
    "atm": 101_325.0,
}

_ENERGY_PER_MOLE_FACTORS = {
    "J/mol": 1.0,
    "kJ/mol": 1000.0,
    "J/kmol": 0.001,
    "kJ/kmol": 1.0,
}

_POWER_FACTORS = {
    "W": 1.0,
    "kW": 1000.0,
    "MW": 1_000_000.0,
}


def molar_flow_to_si(value: float, unit: str) -> float:
    return _scaled(value, unit, _FLOW_FACTORS, "molar flow")


def pressure_to_si(value: float, unit: str) -> float:
    return _scaled(value, unit, _PRESSURE_FACTORS, "pressure")


def energy_per_mole_to_si(value: float, unit: str) -> float:
    return _scaled(value, unit, _ENERGY_PER_MOLE_FACTORS, "molar energy")


def power_to_si(value: float, unit: str) -> float:
    return _scaled(value, unit, _POWER_FACTORS, "power")


def temperature_to_si(value: float, unit: str) -> float:
    if unit == "K":
        result = value
    elif unit in {"degC", "°C", "C"}:
        result = value + 273.15
    else:
        raise ValidationError(
            "UNSUPPORTED_UNIT",
            f"Unsupported temperature unit {unit!r}",
            {"quantity": "temperature", "unit": unit},
        )
    if result <= 0:
        raise ValidationError(
            "INVALID_TEMPERATURE",
            "Absolute temperature must be greater than zero",
            {"value_si": result},
        )
    return result


def _scaled(
    value: float, unit: str, factors: dict[str, float], quantity: str
) -> float:
    try:
        factor = factors[unit]
    except KeyError as exc:
        raise ValidationError(
            "UNSUPPORTED_UNIT",
            f"Unsupported {quantity} unit {unit!r}",
            {"quantity": quantity, "unit": unit},
        ) from exc
    return float(value) * factor

