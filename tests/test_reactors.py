from __future__ import annotations

import math
import unittest
from pathlib import Path

from openplant.errors import ValidationError
from openplant.io import load_project
from openplant.models import Project
from openplant.solver import SimulationSolver


def reactor_project(unit_type: str, *, stoichiometry: dict[str, float] | None = None) -> Project:
    properties = {
        "molecular_weight": 0.05,
        "liquid_heat_capacity": 100.0,
        "gas_heat_capacity": 60.0,
        "liquid_molar_volume": 0.001,
    }
    return Project.from_dict(
        {
            "schema_version": "1.0",
            "name": f"first-order {unit_type}",
            "components": [
                {"id": "a", "name": "A", "ideal_properties": properties},
                {"id": "b", "name": "B", "ideal_properties": properties},
            ],
            "flowsheet": {
                "units": [
                    {
                        "id": "feed",
                        "type": "source",
                        "parameters": {
                            "state": {
                                "molar_flow": {"value": 1, "unit": "mol/s"},
                                "mole_fractions": {"a": 1.0},
                                "temperature": {"value": 298.15, "unit": "K"},
                                "pressure": {"value": 1, "unit": "bar"},
                                "phase": "liquid",
                            }
                        },
                    },
                    {
                        "id": "reactor",
                        "type": unit_type,
                        "parameters": {
                            "volume": {"value": 1, "unit": "m3"},
                            "rate_constant": {"value": 0.001, "unit": "1/s"},
                            "reactant": "a",
                            "stoichiometry": stoichiometry or {"a": -1, "b": 1},
                        },
                    },
                    {"id": "product", "type": "sink", "parameters": {}},
                ],
                "connections": [
                    {
                        "id": "feed_stream",
                        "source": {"unit": "feed", "port": "out"},
                        "target": {"unit": "reactor", "port": "in"},
                    },
                    {
                        "id": "product_stream",
                        "source": {"unit": "reactor", "port": "out"},
                        "target": {"unit": "product", "port": "in"},
                    },
                ],
            },
        }
    )


class ReactorTests(unittest.TestCase):
    def test_cstr_first_order_design_equation(self) -> None:
        result = SimulationSolver().solve(reactor_project("cstr"))
        calculation = result.unit_calculations["reactor"]
        self.assertAlmostEqual(calculation["residence_time"]["value"], 1000.0)
        self.assertAlmostEqual(calculation["conversion"], 0.5)
        self.assertAlmostEqual(result.streams["product_stream"].mole_fractions["b"], 0.5)
        self.assertEqual(result.status, "solved")
        self.assertTrue(all(item.passed for item in result.residuals))
        self.assertTrue(all(item.passed for item in result.boundary_residuals))

    def test_pfr_first_order_design_equation(self) -> None:
        result = SimulationSolver().solve(reactor_project("pfr"))
        expected = 1.0 - math.exp(-1.0)
        self.assertAlmostEqual(
            result.unit_calculations["reactor"]["conversion"], expected
        )
        self.assertAlmostEqual(
            result.streams["product_stream"].mole_fractions["b"], expected
        )

    def test_reactor_rejects_non_limiting_kinetic_reactant(self) -> None:
        project = reactor_project("cstr", stoichiometry={"a": -1, "b": -2})
        with self.assertRaisesRegex(ValidationError, "REACTANT_DEPLETION"):
            SimulationSolver().solve(project)

    def test_comparison_example_includes_reaction_heat_in_duty(self) -> None:
        root = Path(__file__).resolve().parents[1]
        result = SimulationSolver().solve(
            load_project(root / "examples" / "cstr_pfr_comparison.json")
        )
        cstr = result.unit_calculations["cstr"]
        pfr = result.unit_calculations["pfr"]
        self.assertAlmostEqual(cstr["energy_transfer"]["value"], -25_000.0)
        self.assertAlmostEqual(
            pfr["energy_transfer"]["value"],
            -50_000.0 * (1.0 - math.exp(-1.0)),
        )
        self.assertGreater(pfr["conversion"], cstr["conversion"])
        self.assertTrue(all(item.passed for item in result.residuals))
        self.assertTrue(all(item.passed for item in result.boundary_residuals))

    def test_specified_volumetric_flow_overrides_property_inference(self) -> None:
        data = reactor_project("cstr").to_dict()
        reactor = next(
            unit for unit in data["flowsheet"]["units"] if unit["id"] == "reactor"
        )
        reactor["parameters"]["volumetric_flow"] = {
            "value": 2.0,
            "unit": "L/s",
        }
        result = SimulationSolver().solve(Project.from_dict(data))
        calculation = result.unit_calculations["reactor"]
        self.assertAlmostEqual(calculation["residence_time"]["value"], 500.0)
        self.assertEqual(calculation["volumetric_flow_basis"], "specified")

    def test_gas_reactor_infers_ideal_gas_volumetric_flow(self) -> None:
        data = reactor_project("pfr").to_dict()
        feed = next(
            unit for unit in data["flowsheet"]["units"] if unit["id"] == "feed"
        )
        feed["parameters"]["state"]["phase"] = "gas"
        result = SimulationSolver().solve(Project.from_dict(data))
        calculation = result.unit_calculations["reactor"]
        expected_flow = 8.31446261815324 * 298.15 / 100_000.0
        self.assertAlmostEqual(
            calculation["volumetric_flow"]["value"], expected_flow
        )
        self.assertEqual(
            calculation["volumetric_flow_basis"], "ideal gas inlet state"
        )


if __name__ == "__main__":
    unittest.main()
