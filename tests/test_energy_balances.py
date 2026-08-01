from __future__ import annotations

import unittest

from openplant.models import Project
from openplant.solver import SimulationSolver


def connection(identifier: str, source: str, target: str) -> dict[str, object]:
    return {
        "id": identifier,
        "source": {"unit": source, "port": "out"},
        "target": {"unit": target, "port": "in"},
    }


def water_process(unit: dict[str, object]) -> Project:
    return Project.from_dict(
        {
            "schema_version": "1.0",
            "name": "ideal energy case",
            "components": [{"id": "water", "name": "Water"}],
            "flowsheet": {
                "units": [
                    {
                        "id": "feed",
                        "type": "source",
                        "parameters": {
                            "state": {
                                "molar_flow": {"value": 10, "unit": "mol/s"},
                                "mole_fractions": {"water": 1.0},
                                "temperature": {"value": 25, "unit": "degC"},
                                "pressure": {"value": 1, "unit": "bar"},
                                "phase": "liquid",
                            }
                        },
                    },
                    unit,
                    {"id": "product", "type": "sink", "parameters": {}},
                ],
                "connections": [
                    connection("feed_stream", "feed", str(unit["id"])),
                    connection("product_stream", str(unit["id"]), "product"),
                ],
            },
        }
    )


class EnergyBalanceTests(unittest.TestCase):
    def test_heater_outlet_temperature_calculates_duty(self) -> None:
        model = water_process(
            {
                "id": "heater",
                "type": "heater",
                "parameters": {
                    "outlet_temperature": {"value": 75, "unit": "degC"}
                },
            }
        )
        result = SimulationSolver().solve(model)
        outlet = result.streams["product_stream"]
        self.assertAlmostEqual(outlet.temperature or 0.0, 348.15)
        duty = result.unit_calculations["heater"]["energy_transfer"]["value"]
        self.assertAlmostEqual(duty, 37_650.0)
        self.assertEqual(
            result.unit_calculations["heater"]["property_method"]["package"],
            "openplant.raoult-v1",
        )
        self.assertTrue(
            all(item.passed for item in result.residuals if item.quantity == "energy")
        )
        boundary_energy = [
            item for item in result.boundary_residuals if item.quantity == "energy"
        ]
        self.assertEqual(len(boundary_energy), 1)
        self.assertTrue(boundary_energy[0].passed)
        self.assertEqual(boundary_energy[0].tolerance.relative, 1e-7)

    def test_heater_duty_calculates_outlet_temperature(self) -> None:
        model = water_process(
            {
                "id": "heater",
                "type": "heater",
                "parameters": {"duty": {"value": 37.65, "unit": "kW"}},
            }
        )
        result = SimulationSolver().solve(model)
        self.assertAlmostEqual(
            result.streams["product_stream"].temperature or 0.0, 348.15
        )

    def test_pump_calculates_incompressible_work(self) -> None:
        model = water_process(
            {
                "id": "pump",
                "type": "pump",
                "parameters": {
                    "outlet_pressure": {"value": 5, "unit": "bar"},
                    "efficiency": 0.8,
                },
            }
        )
        result = SimulationSolver().solve(model)
        work = result.unit_calculations["pump"]["energy_transfer"]["value"]
        self.assertAlmostEqual(work, 90.35, places=6)
        self.assertAlmostEqual(result.streams["product_stream"].pressure or 0.0, 500_000)

    def test_valve_is_isenthalpic(self) -> None:
        model = water_process(
            {
                "id": "valve",
                "type": "valve",
                "parameters": {"outlet_pressure": {"value": 0.5, "unit": "bar"}},
            }
        )
        result = SimulationSolver().solve(model)
        inlet = result.streams["feed_stream"]
        outlet = result.streams["product_stream"]
        self.assertAlmostEqual(inlet.molar_enthalpy or 0.0, outlet.molar_enthalpy or 0.0)
        self.assertAlmostEqual(outlet.pressure or 0.0, 50_000)

    def test_custom_component_properties_round_trip(self) -> None:
        component = {
            "id": "teaching-fluid",
            "name": "Teaching Fluid",
            "ideal_properties": {
                "molecular_weight": 0.05,
                "liquid_heat_capacity": 100.0,
                "gas_heat_capacity": 60.0,
                "liquid_molar_volume": 0.00005,
                "source": "course handout",
                "license": "user-supplied",
            },
        }
        project = Project.from_dict(
            {
                "schema_version": "1.0",
                "name": "custom",
                "components": [component],
                "flowsheet": {"units": [], "connections": []},
            }
        )
        self.assertEqual(project.to_dict()["components"][0], component)


if __name__ == "__main__":
    unittest.main()
