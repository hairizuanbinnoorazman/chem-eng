"""Educational vapor-liquid equilibrium and equation-of-state models."""

from __future__ import annotations

from dataclasses import dataclass
from math import exp, log, sqrt

from openplant.errors import ValidationError
from openplant.models import MaterialState
from openplant.thermo import IdealThermodynamicPackage

R = 8.31446261815324
MMHG_TO_PA = 133.32236842105263


@dataclass(frozen=True, slots=True)
class AntoineCorrelation:
    a: float
    b: float
    c: float
    minimum_temperature: float
    maximum_temperature: float
    source: str = "NIST Chemistry WebBook Antoine table; coefficients transcribed for educational use"
    license: str = "NIST SRD terms apply to source; small factual coefficient selection"

    def vapor_pressure(self, temperature: float) -> float:
        if not self.minimum_temperature <= temperature <= self.maximum_temperature:
            raise ValidationError(
                "PROPERTY_OUT_OF_RANGE",
                "Temperature is outside the Antoine correlation range",
                {
                    "temperature": temperature,
                    "valid_range": [self.minimum_temperature, self.maximum_temperature],
                },
            )
        celsius = temperature - 273.15
        return 10.0 ** (self.a - self.b / (self.c + celsius)) * MMHG_TO_PA


ANTOINE: dict[str, AntoineCorrelation] = {
    "water": AntoineCorrelation(8.07131, 1730.63, 233.426, 274.15, 373.15),
    "methanol": AntoineCorrelation(8.08097, 1582.271, 239.726, 288.15, 373.15),
    "ethanol": AntoineCorrelation(8.20417, 1642.89, 230.300, 216.15, 353.15),
    "acetone": AntoineCorrelation(7.11714, 1210.595, 229.664, 241.15, 350.15),
    "benzene": AntoineCorrelation(6.90565, 1211.033, 220.790, 278.68, 377.15),
    "toluene": AntoineCorrelation(6.95464, 1344.800, 219.480, 279.15, 410.15),
}

# Constant heats of vaporization [J/mol], suitable only for teaching examples.
HEAT_OF_VAPORIZATION = {
    "water": 40_650.0,
    "methanol": 35_210.0,
    "ethanol": 38_560.0,
    "acetone": 29_100.0,
    "benzene": 30_720.0,
    "toluene": 33_180.0,
}


@dataclass(frozen=True, slots=True)
class ConvergenceReport:
    converged: bool
    iterations: int
    residual: float
    method: str

    def to_dict(self) -> dict[str, object]:
        return {
            "converged": self.converged,
            "iterations": self.iterations,
            "residual": self.residual,
            "method": self.method,
        }


@dataclass(frozen=True, slots=True)
class FlashResult:
    vapor: MaterialState
    liquid: MaterialState
    vapor_fraction: float
    report: ConvergenceReport


class RaoultLawPackage(IdealThermodynamicPackage):
    name = "openplant.raoult-v1"

    def vapor_pressure(self, component_id: str, temperature: float) -> float:
        try:
            correlation = ANTOINE[component_id]
        except KeyError as exc:
            raise ValidationError(
                "MISSING_VAPOR_PRESSURE",
                "No Antoine correlation is available for this component",
                {"component_id": component_id},
            ) from exc
        return correlation.vapor_pressure(temperature)

    def k_values(self, composition: dict[str, float], temperature: float, pressure: float) -> dict[str, float]:
        if pressure <= 0:
            raise ValidationError("INVALID_PRESSURE", "Flash pressure must be positive", {"pressure": pressure})
        return {
            component_id: self.vapor_pressure(component_id, temperature) / pressure
            for component_id in composition
        }

    def molar_enthalpy(self, state: MaterialState) -> float:
        if state.molar_enthalpy is not None:
            return state.molar_enthalpy
        if state.temperature is None:
            raise ValidationError("MISSING_TEMPERATURE", "Enthalpy calculation requires temperature", {})
        phase = state.phase or "liquid"
        sensible = super().molar_enthalpy(state)
        if phase in {"gas", "vapor"}:
            latent = 0.0
            for component_id, fraction in state.mole_fractions.items():
                try:
                    latent += fraction * HEAT_OF_VAPORIZATION[component_id]
                except KeyError as exc:
                    raise ValidationError(
                        "MISSING_HEAT_OF_VAPORIZATION",
                        "Vapor enthalpy needs heat-of-vaporization data",
                        {"component_id": component_id},
                    ) from exc
            return sensible + latent
        return sensible

    def tp_flash(self, feed: MaterialState, temperature: float, pressure: float) -> FlashResult:
        z = feed.mole_fractions
        k = self.k_values(z, temperature, pressure)
        bubble_test = sum(z[item] * k[item] for item in z)
        dew_test = sum(z[item] / k[item] for item in z)
        if bubble_test <= 1.0:
            beta = 0.0
            iterations = 0
            residual = 1.0 - bubble_test
        elif dew_test <= 1.0:
            beta = 1.0
            iterations = 0
            residual = 1.0 - dew_test
        else:
            beta, iterations, residual = _rachford_rice(z, k)
        x_raw = {item: z[item] / (1.0 + beta * (k[item] - 1.0)) for item in z}
        y_raw = {item: k[item] * x_raw[item] for item in z}
        x = _normalize(x_raw)
        y = _normalize(y_raw)
        liquid = MaterialState(
            molar_flow=feed.molar_flow * (1.0 - beta),
            mole_fractions=x,
            temperature=temperature,
            pressure=pressure,
            phase="liquid",
            vapor_fraction=0.0,
        )
        vapor = MaterialState(
            molar_flow=feed.molar_flow * beta,
            mole_fractions=y,
            temperature=temperature,
            pressure=pressure,
            phase="vapor",
            vapor_fraction=1.0,
        )
        liquid = liquid.with_thermodynamics(molar_enthalpy=self.molar_enthalpy(liquid))
        vapor = vapor.with_thermodynamics(molar_enthalpy=self.molar_enthalpy(vapor))
        return FlashResult(
            vapor=vapor,
            liquid=liquid,
            vapor_fraction=beta,
            report=ConvergenceReport(True, iterations, residual, "Rachford-Rice bisection"),
        )

    def equilibrium_state(self, state: MaterialState) -> MaterialState:
        """Return the physically stable TP phase for an overall stream state."""
        if state.temperature is None or state.pressure is None:
            raise ValidationError(
                "PHASE_REQUIRES_TP",
                "Automatic phase determination requires both temperature and pressure",
                {},
            )
        result = self.tp_flash(state, state.temperature, state.pressure)
        beta = result.vapor_fraction
        if beta <= 1e-10:
            phase = "liquid"
            beta = 0.0
            enthalpy = result.liquid.molar_enthalpy
        elif beta >= 1.0 - 1e-10:
            phase = "vapor"
            beta = 1.0
            enthalpy = result.vapor.molar_enthalpy
        else:
            phase = "two-phase"
            enthalpy = (
                beta * (result.vapor.molar_enthalpy or 0.0)
                + (1.0 - beta) * (result.liquid.molar_enthalpy or 0.0)
            )
        return MaterialState(
            molar_flow=state.molar_flow,
            mole_fractions=dict(state.mole_fractions),
            temperature=state.temperature,
            pressure=state.pressure,
            phase=phase,
            vapor_fraction=beta,
            molar_enthalpy=enthalpy,
        )

    def ph_flash(
        self,
        feed: MaterialState,
        pressure: float,
        target_molar_enthalpy: float,
        minimum_temperature: float | None = None,
        maximum_temperature: float | None = None,
    ) -> FlashResult:
        low, high = self._shared_temperature_range(feed.mole_fractions)
        if minimum_temperature is not None:
            low = max(low, minimum_temperature)
        if maximum_temperature is not None:
            high = min(high, maximum_temperature)
        low_value = self._flash_enthalpy(feed, low, pressure) - target_molar_enthalpy
        high_value = self._flash_enthalpy(feed, high, pressure) - target_molar_enthalpy
        if low_value * high_value > 0:
            raise ValidationError(
                "PH_FLASH_NOT_BRACKETED",
                "Target enthalpy is outside the supported flash temperature range",
                {"minimum_temperature": low, "maximum_temperature": high},
            )
        result = self.tp_flash(feed, low, pressure)
        residual = low_value
        for iteration in range(1, 101):
            midpoint = 0.5 * (low + high)
            result = self.tp_flash(feed, midpoint, pressure)
            value = _result_enthalpy(result) - target_molar_enthalpy
            residual = value
            if abs(value) <= max(1e-7 * max(abs(target_molar_enthalpy), 1.0), 1e-6):
                return FlashResult(
                    result.vapor,
                    result.liquid,
                    result.vapor_fraction,
                    ConvergenceReport(True, iteration, value, "PH flash temperature bisection"),
                )
            if low_value * value <= 0:
                high = midpoint
            else:
                low = midpoint
                low_value = value
        raise ValidationError(
            "FLASH_DID_NOT_CONVERGE",
            "PH flash exceeded its iteration limit",
            {"iterations": 100, "residual": residual},
        )

    def bubble_point_temperature(self, composition: dict[str, float], pressure: float) -> tuple[float, ConvergenceReport]:
        return self._temperature_root(composition, pressure, bubble=True)

    def dew_point_temperature(self, composition: dict[str, float], pressure: float) -> tuple[float, ConvergenceReport]:
        return self._temperature_root(composition, pressure, bubble=False)

    def _temperature_root(
        self, composition: dict[str, float], pressure: float, *, bubble: bool
    ) -> tuple[float, ConvergenceReport]:
        low, high = self._shared_temperature_range(composition)

        def objective(temperature: float) -> float:
            k = self.k_values(composition, temperature, pressure)
            if bubble:
                return sum(composition[item] * k[item] for item in composition) - 1.0
            return sum(composition[item] / k[item] for item in composition) - 1.0

        low_value = objective(low)
        high_value = objective(high)
        if low_value * high_value > 0:
            raise ValidationError(
                "SATURATION_NOT_BRACKETED",
                "Bubble or dew point is outside the shared correlation range",
                {"pressure": pressure, "valid_range": [low, high]},
            )
        value = low_value
        for iteration in range(1, 101):
            midpoint = 0.5 * (low + high)
            value = objective(midpoint)
            if abs(value) <= 1e-10:
                return midpoint, ConvergenceReport(True, iteration, value, "temperature bisection")
            if low_value * value <= 0:
                high = midpoint
            else:
                low = midpoint
                low_value = value
        raise ValidationError("FLASH_DID_NOT_CONVERGE", "Saturation calculation did not converge", {"residual": value})

    def _shared_temperature_range(self, composition: dict[str, float]) -> tuple[float, float]:
        correlations: list[AntoineCorrelation] = []
        for component_id in composition:
            try:
                correlations.append(ANTOINE[component_id])
            except KeyError as exc:
                raise ValidationError(
                    "MISSING_VAPOR_PRESSURE", "No Antoine correlation is available", {"component_id": component_id}
                ) from exc
        low = max(item.minimum_temperature for item in correlations)
        high = min(item.maximum_temperature for item in correlations)
        if low >= high:
            raise ValidationError("NO_SHARED_PROPERTY_RANGE", "Components have no shared Antoine temperature range", {})
        return low, high

    def _flash_enthalpy(self, feed: MaterialState, temperature: float, pressure: float) -> float:
        return _result_enthalpy(self.tp_flash(feed, temperature, pressure))

    def provenance_for(self, state: MaterialState) -> dict[str, object]:
        result = super().provenance_for(state)
        result["package"] = self.name
        result["phase_equilibrium"] = {
            component_id: {
                "method": "Antoine vapor pressure with ideal Raoult law",
                "source": ANTOINE[component_id].source if component_id in ANTOINE else "unavailable",
                "license": ANTOINE[component_id].license if component_id in ANTOINE else "unavailable",
            }
            for component_id in state.mole_fractions
        }
        return result


@dataclass(frozen=True, slots=True)
class CriticalProperties:
    critical_temperature: float
    critical_pressure: float
    acentric_factor: float


CRITICAL_PROPERTIES = {
    "methane": CriticalProperties(190.564, 4.5992e6, 0.01142),
    "ethane": CriticalProperties(305.322, 4.8722e6, 0.0995),
    "propane": CriticalProperties(369.83, 4.248e6, 0.1523),
    "n-butane": CriticalProperties(425.12, 3.796e6, 0.2002),
    "carbon-dioxide": CriticalProperties(304.1282, 7.3773e6, 0.22394),
}


class PengRobinsonPackage(RaoultLawPackage):
    """Limited Peng-Robinson vapor-phase calculation for light compounds."""

    name = "openplant.peng-robinson-v1"

    def compressibility_factor(self, state: MaterialState) -> float:
        if state.temperature is None or state.pressure is None:
            raise ValidationError("MISSING_STATE", "Peng-Robinson needs temperature and pressure", {})
        a_mix = 0.0
        b_mix = 0.0
        a_values: dict[str, float] = {}
        for component_id, fraction in state.mole_fractions.items():
            try:
                critical = CRITICAL_PROPERTIES[component_id]
            except KeyError as exc:
                raise ValidationError(
                    "EOS_COMPONENT_NOT_SUPPORTED", "Component is outside the Peng-Robinson support set", {"component_id": component_id}
                ) from exc
            kappa = 0.37464 + 1.54226 * critical.acentric_factor - 0.26992 * critical.acentric_factor**2
            alpha = (1.0 + kappa * (1.0 - sqrt(state.temperature / critical.critical_temperature))) ** 2
            a_values[component_id] = 0.45724 * R**2 * critical.critical_temperature**2 * alpha / critical.critical_pressure
            b_mix += fraction * 0.07780 * R * critical.critical_temperature / critical.critical_pressure
        for first, first_fraction in state.mole_fractions.items():
            for second, second_fraction in state.mole_fractions.items():
                a_mix += first_fraction * second_fraction * sqrt(a_values[first] * a_values[second])
        a_term = a_mix * state.pressure / (R**2 * state.temperature**2)
        b_term = b_mix * state.pressure / (R * state.temperature)
        roots = _cubic_real_roots(
            -(1.0 - b_term),
            a_term - 3.0 * b_term**2 - 2.0 * b_term,
            -(a_term * b_term - b_term**2 - b_term**3),
        )
        physical = [root for root in roots if root > b_term]
        if not physical:
            raise ValidationError("EOS_NO_PHYSICAL_ROOT", "Peng-Robinson found no physical root", {})
        return max(physical)


    def fugacity_coefficients(self, state: MaterialState) -> dict[str, float]:
        """Return vapor-root Peng–Robinson fugacity coefficients."""
        if state.temperature is None or state.pressure is None:
            raise ValidationError(
                "MISSING_STATE", "Peng-Robinson needs temperature and pressure", {}
            )
        a_values: dict[str, float] = {}
        b_values: dict[str, float] = {}
        for component_id in state.mole_fractions:
            try:
                critical = CRITICAL_PROPERTIES[component_id]
            except KeyError as exc:
                raise ValidationError(
                    "EOS_COMPONENT_NOT_SUPPORTED",
                    "Component is outside the Peng-Robinson support set",
                    {"component_id": component_id},
                ) from exc
            kappa = (
                0.37464
                + 1.54226 * critical.acentric_factor
                - 0.26992 * critical.acentric_factor**2
            )
            alpha = (
                1.0
                + kappa
                * (1.0 - sqrt(state.temperature / critical.critical_temperature))
            ) ** 2
            a_values[component_id] = (
                0.45724
                * R**2
                * critical.critical_temperature**2
                * alpha
                / critical.critical_pressure
            )
            b_values[component_id] = (
                0.07780
                * R
                * critical.critical_temperature
                / critical.critical_pressure
            )
        a_mix = sum(
            first_fraction
            * second_fraction
            * sqrt(a_values[first] * a_values[second])
            for first, first_fraction in state.mole_fractions.items()
            for second, second_fraction in state.mole_fractions.items()
        )
        b_mix = sum(
            fraction * b_values[component_id]
            for component_id, fraction in state.mole_fractions.items()
        )
        a_term = a_mix * state.pressure / (R**2 * state.temperature**2)
        b_term = b_mix * state.pressure / (R * state.temperature)
        z_factor = self.compressibility_factor(state)
        if b_term <= 0 or z_factor <= b_term:
            raise ValidationError(
                "EOS_INVALID_STATE", "Peng-Robinson state is not logarithmically valid", {}
            )
        logarithm = log(
            (z_factor + (1.0 + sqrt(2.0)) * b_term)
            / (z_factor + (1.0 - sqrt(2.0)) * b_term)
        )
        coefficients: dict[str, float] = {}
        for component_id in state.mole_fractions:
            cross_sum = sum(
                fraction * sqrt(a_values[component_id] * a_values[other])
                for other, fraction in state.mole_fractions.items()
            )
            b_ratio = b_values[component_id] / b_mix
            log_phi = (
                b_ratio * (z_factor - 1.0)
                - log(z_factor - b_term)
                - a_term
                / (2.0 * sqrt(2.0) * b_term)
                * (2.0 * cross_sum / a_mix - b_ratio)
                * logarithm
            )
            coefficients[component_id] = exp(log_phi)
        return coefficients

def _rachford_rice(z: dict[str, float], k: dict[str, float]) -> tuple[float, int, float]:
    low = 0.0
    high = 1.0
    value = 0.0
    for iteration in range(1, 101):
        beta = 0.5 * (low + high)
        value = sum(z[item] * (k[item] - 1.0) / (1.0 + beta * (k[item] - 1.0)) for item in z)
        if abs(value) <= 1e-12:
            return beta, iteration, value
        if value > 0:
            low = beta
        else:
            high = beta
    raise ValidationError("FLASH_DID_NOT_CONVERGE", "Rachford-Rice exceeded its iteration limit", {"residual": value})


def _normalize(values: dict[str, float]) -> dict[str, float]:
    total = sum(values.values())
    if total <= 0:
        raise ValidationError("INVALID_PHASE_COMPOSITION", "Calculated phase composition is empty", {})
    return {key: value / total for key, value in values.items()}


def _result_enthalpy(result: FlashResult) -> float:
    total = result.vapor.molar_flow + result.liquid.molar_flow
    if total <= 0:
        return 0.0
    return (
        result.vapor.molar_flow * (result.vapor.molar_enthalpy or 0.0)
        + result.liquid.molar_flow * (result.liquid.molar_enthalpy or 0.0)
    ) / total


def _cubic_real_roots(a: float, b: float, c: float) -> list[float]:
    # Durand-Kerner avoids a NumPy dependency in the calculation core.
    roots = [complex(1.0, 0.0), complex(-0.5, 0.866), complex(-0.5, -0.866)]
    for _ in range(100):
        next_roots: list[complex] = []
        maximum_change = 0.0
        for index, root in enumerate(roots):
            polynomial = root**3 + a * root**2 + b * root + c
            denominator = 1.0 + 0.0j
            for other_index, other in enumerate(roots):
                if index != other_index:
                    denominator *= root - other
            updated = root - polynomial / denominator
            maximum_change = max(maximum_change, abs(updated - root))
            next_roots.append(updated)
        roots = next_roots
        if maximum_change < 1e-13:
            break
    return sorted(root.real for root in roots if abs(root.imag) < 1e-8)
