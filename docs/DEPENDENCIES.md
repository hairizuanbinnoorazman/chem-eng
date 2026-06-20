# Dependency and data license register

| Item | Purpose | License / terms | Redistribution decision |
|---|---|---|---|
| Python | Calculation engine | PSF License | Runtime prerequisite; not redistributed |
| FastAPI | Phase 4 HTTP API | MIT | Package dependency |
| Pydantic | API validation and schema | MIT | Package dependency |
| Uvicorn | Local ASGI server | BSD-3-Clause | Package dependency |
| Pint | General unit conversion | BSD-3-Clause | Package dependency; core adapter remains the stable boundary |
| NumPy | Numerical arrays and future EOS work | BSD-3-Clause | Package dependency |
| SciPy | Root finding and flash calculations | BSD-3-Clause | Package dependency |
| chemicals | Property-provider integration | MIT | Package dependency; no upstream dataset is bundled automatically |
| thermo | Thermodynamic-provider integration | MIT | Package dependency; accessed behind OpenPlant interfaces |
| React | Browser client | MIT | Package dependency |
| React Flow | Flowsheet editor | MIT | Package dependency |
| Vite | Web build tooling | MIT | Development dependency |

## Built-in educational constants

The small constant-heat-capacity catalog in `openplant.thermo` contains rounded
factual values for teaching examples. Each result identifies the method,
validity range, source category, and license category. It is not a copy of NIST
SRD, DIPPR, or another restricted database. No third-party property database is
redistributed by this repository.
