from __future__ import annotations

import unittest

from openplant.models import Project
from openplant.solver import SimulationSolver


def project(
    sources: list[tuple[str, float, dict[str, float]]],
    split_fractions: list[float] | None = None,
) -> Project:
    components = sorted(
        {
            component_id
            for _, _, composition in sources
            for component_id in composition
        }
    )
    units: list[dict[str, object]] = []
    connections: list[dict[str, object]] = []

    for index, (source_id, flow, composition) in enumerate(sources, start=1):
        units.append(
            {
                "id": source_id,
                "type": "source",
                "parameters": {
                    "state": {
                        "molar_flow": {"value": flow, "unit": "mol/s"},
                        "mole_fractions": composition,
                    }
                },
            }
        )

    if len(sources) == 1:
        upstream_unit = sources[0][0]
        upstream_port = "out"
    else:
        units.append(
            {
                "id": "mixer",
                "type": "mixer",
                "parameters": {"inlet_count": len(sources)},
            }
        )
        for index, (source_id, _, _) in enumerate(sources, start=1):
            connections.append(
                connection(
                    f"{source_id}_to_mixer",
                    source_id,
                    "out",
                    "mixer",
                    f"in_{index}",
                )
            )
        upstream_unit = "mixer"
        upstream_port = "out"

    if split_fractions is None:
        units.append({"id": "sink", "type": "sink", "parameters": {}})
        connections.append(
            connection("product", upstream_unit, upstream_port, "sink", "in")
        )
    else:
        units.append(
            {
                "id": "splitter",
                "type": "splitter",
                "parameters": {
                    "outlet_count": len(split_fractions),
                    "split_fractions": split_fractions,
                },
            }
        )
        connections.append(
            connection(
                "feed_to_splitter", upstream_unit, upstream_port, "splitter", "in"
            )
        )
        for index in range(len(split_fractions)):
            sink_id = f"sink_{index + 1}"
            units.append({"id": sink_id, "type": "sink", "parameters": {}})
            connections.append(
                connection(
                    f"product_{index + 1}",
                    "splitter",
                    f"out_{index + 1}",
                    sink_id,
                    "in",
                )
            )

    return Project.from_dict(
        {
            "schema_version": "1.0",
            "name": "golden case",
            "components": [
                {"id": component_id, "name": component_id.title()}
                for component_id in components
            ],
            "flowsheet": {"units": units, "connections": connections},
        }
    )


def connection(
    connection_id: str,
    source_unit: str,
    source_port: str,
    target_unit: str,
    target_port: str,
) -> dict[str, object]:
    return {
        "id": connection_id,
        "source": {"unit": source_unit, "port": source_port},
        "target": {"unit": target_unit, "port": target_port},
    }


class GoldenMaterialBalanceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.solver = SimulationSolver()

    def test_01_single_component_pass_through(self) -> None:
        result = self.solver.solve(project([("feed", 10.0, {"water": 1.0})]))
        self.assertEqual(result.status, "solved")
        self.assertAlmostEqual(result.streams["product"].molar_flow, 10.0)

    def test_02_equal_flow_binary_mixer(self) -> None:
        result = self.solver.solve(
            project(
                [
                    ("water_feed", 10.0, {"water": 1.0}),
                    ("ethanol_feed", 10.0, {"ethanol": 1.0}),
                ]
            )
        )
        product = result.streams["product"]
        self.assertAlmostEqual(product.molar_flow, 20.0)
        self.assertEqual(product.mole_fractions, {"water": 0.5, "ethanol": 0.5})

    def test_03_unequal_flow_ternary_mixer(self) -> None:
        result = self.solver.solve(
            project(
                [
                    ("feed_a", 10.0, {"a": 0.8, "b": 0.2}),
                    ("feed_b", 30.0, {"b": 0.5, "c": 0.5}),
                ]
            )
        )
        product = result.streams["product"]
        self.assertAlmostEqual(product.mole_fractions["a"], 0.2)
        self.assertAlmostEqual(product.mole_fractions["b"], 0.425)
        self.assertAlmostEqual(product.mole_fractions["c"], 0.375)

    def test_04_two_way_splitter(self) -> None:
        result = self.solver.solve(
            project(
                [("feed", 100.0, {"water": 0.7, "ethanol": 0.3})],
                [0.25, 0.75],
            )
        )
        self.assertAlmostEqual(result.streams["product_1"].molar_flow, 25.0)
        self.assertAlmostEqual(result.streams["product_2"].molar_flow, 75.0)
        self.assertTrue(all(residual.passed for residual in result.residuals))
        self.assertTrue(
            all(residual.passed for residual in result.boundary_residuals)
        )
        quantities = {item.quantity for item in result.boundary_residuals}
        self.assertEqual(
            quantities,
            {"total_molar_flow", "component_molar_flow"},
        )

    def test_boundary_residuals_cover_each_component(self) -> None:
        result = self.solver.solve(
            project(
                [("feed", 25.0, {"water": 0.6, "ethanol": 0.4})],
                [0.1, 0.2, 0.7],
            )
        )
        component_residuals = {
            item.component_id: item
            for item in result.boundary_residuals
            if item.quantity == "component_molar_flow"
        }
        self.assertEqual(set(component_residuals), {"ethanol", "water"})
        self.assertTrue(all(item.passed for item in component_residuals.values()))
        self.assertEqual(
            component_residuals["water"].tolerance.relative,
            1e-8,
        )

    def test_05_three_way_splitter_with_inferred_last_fraction(self) -> None:
        model = project(
            [("feed", 80.0, {"a": 0.25, "b": 0.75})],
            [0.2, 0.3, 0.5],
        ).to_dict()
        splitter = next(
            unit
            for unit in model["flowsheet"]["units"]
            if unit["id"] == "splitter"
        )
        splitter["parameters"]["split_fractions"] = [0.2, 0.3]
        result = self.solver.solve(Project.from_dict(model))
        self.assertAlmostEqual(result.streams["product_1"].molar_flow, 16.0)
        self.assertAlmostEqual(result.streams["product_2"].molar_flow, 24.0)
        self.assertAlmostEqual(result.streams["product_3"].molar_flow, 40.0)


if __name__ == "__main__":
    unittest.main()
