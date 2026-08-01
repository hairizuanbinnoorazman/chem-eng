from __future__ import annotations

import unittest

from openplant.errors import ValidationError
from openplant.models import ChemicalComponent, MaterialState, Project
from openplant.phase_equilibrium import PengRobinsonPackage, RaoultLawPackage
from openplant.solver import SimulationSolver


class PhaseEquilibriumTests(unittest.TestCase):
    def setUp(self) -> None:
        self.components = (
            ChemicalComponent("water", "Water"),
            ChemicalComponent("ethanol", "Ethanol"),
        )
        self.package = RaoultLawPackage(self.components)
        self.feed = MaterialState(
            molar_flow=10.0,
            mole_fractions={"water": 0.5, "ethanol": 0.5},
            temperature=351.15,
            pressure=70_000.0,
            phase="liquid",
        )

    def test_water_bubble_point_at_one_atmosphere(self) -> None:
        temperature, report = self.package.bubble_point_temperature(
            {"water": 1.0}, 101_325.0
        )
        self.assertAlmostEqual(temperature, 373.1468, places=3)
        self.assertTrue(report.converged)

    def test_tp_flash_conserves_material_and_enriches_vapor(self) -> None:
        result = self.package.tp_flash(self.feed, 351.15, 70_000.0)
        self.assertAlmostEqual(result.vapor_fraction, 0.15897127, places=6)
        self.assertGreater(
            result.vapor.mole_fractions["ethanol"],
            result.liquid.mole_fractions["ethanol"],
        )
        self.assertAlmostEqual(
            result.vapor.molar_flow + result.liquid.molar_flow,
            self.feed.molar_flow,
        )
        self.assertTrue(result.report.converged)

    def test_equilibrium_state_overrides_inconsistent_declared_phase(self) -> None:
        hot_feed = MaterialState(
            molar_flow=1.0,
            mole_fractions={"water": 1.0},
            temperature=373.15,
            pressure=70_000.0,
            phase="liquid",
        )
        equilibrium = self.package.equilibrium_state(hot_feed)
        self.assertEqual(equilibrium.phase, "vapor")
        self.assertEqual(equilibrium.vapor_fraction, 1.0)

    def test_ph_flash_recovers_tp_flash_temperature(self) -> None:
        tp = self.package.tp_flash(self.feed, 351.15, 70_000.0)
        target = (
            tp.vapor.molar_flow * (tp.vapor.molar_enthalpy or 0.0)
            + tp.liquid.molar_flow * (tp.liquid.molar_enthalpy or 0.0)
        ) / self.feed.molar_flow
        result = self.package.ph_flash(self.feed, 70_000.0, target)
        self.assertAlmostEqual(result.vapor.temperature or 0.0, 351.15, places=5)
        self.assertAlmostEqual(result.vapor_fraction, tp.vapor_fraction, places=5)
        self.assertTrue(result.report.converged)

    def test_property_range_is_enforced(self) -> None:
        with self.assertRaisesRegex(ValidationError, "PROPERTY_OUT_OF_RANGE"):
            self.package.vapor_pressure("ethanol", 400.0)

    def test_peng_robinson_methane_compressibility(self) -> None:
        package = PengRobinsonPackage((ChemicalComponent("methane", "Methane"),))
        state = MaterialState(
            1.0,
            {"methane": 1.0},
            temperature=300.0,
            pressure=5_000_000.0,
            phase="vapor",
        )
        self.assertAlmostEqual(package.compressibility_factor(state), 0.90183, places=4)
        coefficient = package.fugacity_coefficients(state)["methane"]
        self.assertGreater(coefficient, 0.8)
        self.assertLess(coefficient, 1.0)

    def test_flash_separator_reports_convergence_and_balances(self) -> None:
        project = Project.from_dict(
            {
                "schema_version": "1.0",
                "name": "ethanol water flash",
                "components": [item.to_dict() for item in self.components],
                "flowsheet": {
                    "units": [
                        {
                            "id": "feed",
                            "type": "source",
                            "parameters": {"state": self.feed.to_dict()},
                        },
                        {
                            "id": "flash",
                            "type": "flash",
                            "parameters": {
                                "outlet_pressure": {"value": 70, "unit": "kPa"},
                                "outlet_temperature": {"value": 78, "unit": "degC"},
                            },
                        },
                        {"id": "vapor_product", "type": "sink", "parameters": {}},
                        {"id": "liquid_product", "type": "sink", "parameters": {}},
                    ],
                    "connections": [
                        {
                            "id": "feed_stream",
                            "source": {"unit": "feed", "port": "out"},
                            "target": {"unit": "flash", "port": "in"},
                        },
                        {
                            "id": "vapor_stream",
                            "source": {"unit": "flash", "port": "vapor"},
                            "target": {"unit": "vapor_product", "port": "in"},
                        },
                        {
                            "id": "liquid_stream",
                            "source": {"unit": "flash", "port": "liquid"},
                            "target": {"unit": "liquid_product", "port": "in"},
                        },
                    ],
                },
            }
        )
        result = SimulationSolver().solve(project)
        self.assertEqual(result.status, "solved")
        self.assertEqual(result.streams["feed_stream"].phase, "two-phase")
        self.assertAlmostEqual(
            result.streams["feed_stream"].vapor_fraction or 0.0,
            0.15897127,
            places=6,
        )
        self.assertTrue(result.unit_calculations["flash"]["convergence"]["converged"])
        self.assertTrue(all(item.passed for item in result.residuals))


if __name__ == "__main__":
    unittest.main()
