from __future__ import annotations

import json
import unittest
from pathlib import Path

from openplant.errors import DegreesOfFreedomError, ValidationError
from openplant.io import load_project
from openplant.models import MaterialState, Project
from openplant.solver import SimulationSolver

ROOT = Path(__file__).resolve().parents[1]


class ValidationAndSerializationTests(unittest.TestCase):
    def test_example_solves_and_round_trips(self) -> None:
        project = load_project(ROOT / "examples" / "two_feed_split.json")
        encoded = json.loads(json.dumps(project.to_dict()))
        decoded = Project.from_dict(encoded)
        result = SimulationSolver().solve(decoded)

        self.assertEqual(result.status, "solved")
        self.assertAlmostEqual(result.streams["mixed_stream"].molar_flow, 15.0)
        self.assertAlmostEqual(
            result.streams["product_a_stream"].molar_flow, 3.75
        )
        self.assertEqual(result.degrees_of_freedom.flowsheet, 0)
        self.assertTrue(all(residual.passed for residual in result.residuals))

    def test_units_are_converted_to_si(self) -> None:
        state = MaterialState.from_dict(
            {
                "molar_flow": {"value": 36.0, "unit": "kmol/h"},
                "mole_fractions": {"water": 1.0},
                "temperature": {"value": 25.0, "unit": "degC"},
                "pressure": {"value": 1.0, "unit": "bar"},
            }
        )
        self.assertAlmostEqual(state.molar_flow, 10.0)
        self.assertAlmostEqual(state.temperature or 0, 298.15)
        self.assertAlmostEqual(state.pressure or 0, 100_000.0)

    def test_composition_must_sum_to_one(self) -> None:
        with self.assertRaisesRegex(ValidationError, "COMPOSITION_NOT_NORMALIZED"):
            MaterialState(
                molar_flow=1.0,
                mole_fractions={"water": 0.8, "ethanol": 0.1},
            )

    def test_missing_split_specification_is_reported_as_dof(self) -> None:
        project = load_project(ROOT / "examples" / "two_feed_split.json")
        data = project.to_dict()
        splitter = next(
            unit
            for unit in data["flowsheet"]["units"]
            if unit["id"] == "splitter"
        )
        del splitter["parameters"]["split_fractions"]
        incomplete = Project.from_dict(data)
        report = SimulationSolver().analyze_degrees_of_freedom(incomplete)
        self.assertEqual(report.by_unit["splitter"], 1)
        with self.assertRaisesRegex(
            DegreesOfFreedomError, "FLOWSHEET_UNDERSPECIFIED"
        ):
            SimulationSolver().solve(incomplete)

    def test_recycle_is_rejected_explicitly(self) -> None:
        data = load_project(ROOT / "examples" / "two_feed_split.json").to_dict()
        mixer = next(
            unit
            for unit in data["flowsheet"]["units"]
            if unit["id"] == "mixer"
        )
        mixer["parameters"]["inlet_count"] = 3
        data["flowsheet"]["units"] = [
            unit
            for unit in data["flowsheet"]["units"]
            if unit["id"] != "product_b"
        ]
        recycle = next(
            item
            for item in data["flowsheet"]["connections"]
            if item["id"] == "product_b_stream"
        )
        recycle["target"] = {"unit": "mixer", "port": "in_3"}
        with self.assertRaisesRegex(ValidationError, "RECYCLE_NOT_SUPPORTED"):
            SimulationSolver().solve(Project.from_dict(data))

    def test_differing_mixer_temperatures_use_energy_balance(self) -> None:
        data = load_project(ROOT / "examples" / "two_feed_split.json").to_dict()
        ethanol_feed = next(
            unit
            for unit in data["flowsheet"]["units"]
            if unit["id"] == "ethanol_feed"
        )
        ethanol_feed["parameters"]["state"]["temperature"] = {
            "value": 60,
            "unit": "degC",
        }
        result = SimulationSolver().solve(Project.from_dict(data))
        mixed = result.streams["mixed_stream"]
        self.assertIsNotNone(mixed.temperature)
        self.assertAlmostEqual(mixed.temperature or 0.0, 313.1081749)
        energy_residuals = [
            item for item in result.residuals if item.quantity == "energy"
        ]
        self.assertTrue(energy_residuals)
        self.assertTrue(all(item.passed for item in energy_residuals))


if __name__ == "__main__":
    unittest.main()

