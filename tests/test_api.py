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


if __name__ == "__main__":
    unittest.main()
