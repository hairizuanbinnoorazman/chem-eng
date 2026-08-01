from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import httpx

from openplant.api import create_app
from openplant.io import load_project

ROOT = Path(__file__).resolve().parents[1]


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.temporary_directory = tempfile.TemporaryDirectory()
        database = Path(self.temporary_directory.name) / "projects.db"
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=create_app(database)),
            base_url="http://testserver",
        )
        self.project = load_project(ROOT / "examples" / "heater_pump.json").to_dict()

    async def asyncTearDown(self) -> None:
        await self.client.aclose()
        self.temporary_directory.cleanup()

    async def test_health_and_openapi_contract(self) -> None:
        response = await self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["schema_version"], "1.0")
        schema = (await self.client.get("/openapi.json")).json()
        self.assertIn("ProjectSchema", schema["components"]["schemas"])
        self.assertIn("/api/v1/solve", schema["paths"])

    async def test_solve_endpoint_returns_inspectable_result(self) -> None:
        response = await self.client.post(
            "/api/v1/solve", json={"project": self.project}
        )
        self.assertEqual(response.status_code, 200, response.text)
        result = response.json()
        self.assertEqual(result["status"], "solved")
        self.assertTrue(result["steady_state_reached"])
        self.assertIn("heater", result["unit_calculations"])
        self.assertTrue(all(item["passed"] for item in result["residuals"]))
        self.assertTrue(all(item["passed"] for item in result["boundary_residuals"]))
        self.assertEqual(result["tolerance_policy"]["energy"]["relative"], 1e-7)

    async def test_project_crud_round_trip(self) -> None:
        created = await self.client.post(
            "/api/v1/projects", json={"project": self.project}
        )
        self.assertEqual(created.status_code, 201, created.text)
        project_id = created.json()["id"]
        summaries = (await self.client.get("/api/v1/projects")).json()
        self.assertEqual([item["id"] for item in summaries], [project_id])
        loaded = await self.client.get(f"/api/v1/projects/{project_id}")
        self.assertEqual(loaded.json()["project"]["name"], self.project["name"])
        updated_project = dict(self.project)
        updated_project["name"] = "Updated project"
        updated = await self.client.put(
            f"/api/v1/projects/{project_id}",
            json={"project": updated_project},
        )
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()["name"], "Updated project")
        deleted = await self.client.delete(f"/api/v1/projects/{project_id}")
        self.assertEqual(deleted.status_code, 204)
        self.assertEqual(
            (await self.client.get(f"/api/v1/projects/{project_id}")).status_code,
            404,
        )

    async def test_examples_are_available(self) -> None:
        examples = await self.client.get("/api/v1/examples")
        self.assertEqual(examples.status_code, 200)
        identifiers = {item["id"] for item in examples.json()}
        self.assertIn("ethanol_water_flash", identifiers)
        self.assertIn("cstr_pfr_comparison", identifiers)
        project = await self.client.get("/api/v1/examples/ethanol_water_flash")
        self.assertEqual(project.status_code, 200)
        self.assertEqual(project.json()["schema_version"], "1.0")

    async def test_invalid_project_returns_validation_error(self) -> None:
        invalid = dict(self.project)
        invalid["schema_version"] = "99"
        response = await self.client.post(
            "/api/v1/solve", json={"project": invalid}
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "UNSUPPORTED_SCHEMA_VERSION")

    async def test_user_can_create_save_and_solve_a_plant(self) -> None:
        created = await self.client.post(
            "/api/v1/projects", json={"project": self.project}
        )
        self.assertEqual(created.status_code, 201, created.text)

        stored_project = created.json()["project"]
        solved = await self.client.post(
            "/api/v1/solve", json={"project": stored_project}
        )
        self.assertEqual(solved.status_code, 200, solved.text)
        result = solved.json()
        self.assertTrue(result["steady_state_reached"])
        self.assertEqual(result["degrees_of_freedom"]["flowsheet"], 0)
        self.assertTrue(all(item["passed"] for item in result["residuals"]))
        self.assertTrue(all(item["passed"] for item in result["boundary_residuals"]))

    async def test_feed_conditions_determine_phase_automatically(self) -> None:
        feed = next(
            unit for unit in self.project["flowsheet"]["units"]
            if unit["type"] == "source"
        )
        request = {
            "components": self.project["components"],
            "state": {
                **feed["parameters"]["state"],
                "temperature": {"value": 95, "unit": "degC"},
                "pressure": {"value": 50, "unit": "kPa"},
            },
        }
        response = await self.client.post("/api/v1/feed/evaluate", json=request)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["phase"], "vapor")
        self.assertEqual(response.json()["vapor_fraction"], 1.0)
        self.assertEqual(response.json()["state"]["phase"], "vapor")

    async def test_feed_evaluation_explains_unsupported_conditions(self) -> None:
        response = await self.client.post(
            "/api/v1/feed/evaluate",
            json={
                "components": self.project["components"],
                "state": {
                    "molar_flow": {"value": 10, "unit": "mol/s"},
                    "mole_fractions": {"water": 1},
                    "temperature": {"value": 500, "unit": "degC"},
                    "pressure": {"value": 1, "unit": "bar"},
                },
            },
        )
        self.assertEqual(response.status_code, 422)
        detail = response.json()["detail"]
        self.assertEqual(detail["code"], "PROPERTY_OUT_OF_RANGE")
        self.assertIn("valid_range", detail["context"])

    async def test_feed_evaluation_uses_domain_validation_for_drafts(self) -> None:
        response = await self.client.post(
            "/api/v1/feed/evaluate",
            json={
                "components": self.project["components"],
                "state": {
                    "molar_flow": {"value": -1, "unit": "mol/s"},
                    "mole_fractions": {"water": 1},
                    "temperature": {"value": 25, "unit": "degC"},
                    "pressure": {"value": 1, "unit": "bar"},
                },
            },
        )
        self.assertEqual(response.status_code, 422)
        self.assertEqual(response.json()["detail"]["code"], "INVALID_FLOW")


if __name__ == "__main__":
    unittest.main()
