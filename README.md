# OpenPlant

OpenPlant is an open chemical-process simulator intended for teaching. It now
includes a tested calculation engine, versioned FastAPI service, SQLite project
store, and React/TypeScript flowsheet workspace.

## Implemented

- Versioned JSON project format
- Chemical components and molar material states
- Source, mixer, splitter, and sink unit operations
- Directed flowsheet validation and topological execution
- Unit and flowsheet degrees-of-freedom reporting
- Unit and overall-flowsheet material and energy conservation diagnostics
- Calculation-specific, scale-aware residual tolerances exposed in solve results
- Ideal-gas and incompressible-liquid enthalpy models with provenance
- Energy balances for mixers, heaters/coolers, pumps, and valves
- Raoult-law bubble/dew, TP and PH flash, and a two-phase separator
- Limited Peng–Robinson vapor compressibility for light compounds
- Structured warnings and solver errors
- Golden material, energy, flash, API, and browser regression tests
- Local-first FastAPI/SQLite service and React flowsheet editor

The browser application supports project and example selection, drag-and-connect
editing, unit forms, save/load/export, guided tutorial steps, equations, solver
diagnostics, and result tables. Built-in property methods remain educational and
have explicit support limits.

## Run the full application

Install Python and web dependencies:

```bash
uv venv .venv
uv pip install --python .venv/bin/python -e '.[test]'
npm install --prefix web
```

Build the browser client and start the local API/app:

```bash
npm run build --prefix web
.venv/bin/openplant-api
```

Open `http://127.0.0.1:8000`. Projects are stored locally in
`.openplant/openplant.db`; set `OPENPLANT_DB_PATH` to override it.

For client development, run `npm run dev --prefix web` alongside the API.

## Run the CLI

```bash
PYTHONPATH=src python3 -m openplant examples/two_feed_split.json
```

Run all tests and the production build:

```bash
.venv/bin/python -m unittest discover -s tests -v
npm test --prefix web
npm run build --prefix web
```

The command prints a JSON solve result containing stream states, degrees of
freedom, unit and flowsheet-boundary residuals, applied tolerances, warnings,
and execution order.

## Project format

Projects use `schema_version: "1.0"` and are validated when loaded. See
[`examples/two_feed_split.json`](examples/two_feed_split.json).

## Design

The calculation core has no API, database, or user-interface dependencies.
Those layers will consume the versioned project and result schemas. Architectural
decisions are recorded in [`docs/adr`](docs/adr).

The broader roadmap and research are in [`PROJECT_PLAN.md`](PROJECT_PLAN.md).

## License

OpenPlant is available under the [MIT License](LICENSE).
