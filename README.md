# OpenPlant

OpenPlant is an open chemical-process simulator intended for teaching. The
current implementation is the first calculation-engine slice: steady-state,
non-reactive material balances on acyclic flowsheets.

## Implemented

- Versioned JSON project format
- Chemical components and molar material states
- Source, mixer, splitter, and sink unit operations
- Directed flowsheet validation and topological execution
- Unit and flowsheet degrees-of-freedom reporting
- Component and total-molar-flow conservation diagnostics
- Ideal-gas and incompressible-liquid enthalpy models with provenance
- Energy balances for mixers, heaters/coolers, pumps, and valves
- Raoult-law bubble/dew, TP and PH flash, and a two-phase separator
- Limited Peng–Robinson vapor compressibility for light compounds
- Structured warnings and solver errors
- Five golden examples and a dependency-free test suite

Phase 3 adds bounded phase-equilibrium calculations with structured convergence
reports. The built-in methods remain educational and have explicit support limits.

## Run

No third-party runtime dependencies are required.

```bash
PYTHONPATH=src python3 -m openplant examples/two_feed_split.json
```

Run the tests:

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

The command prints a JSON solve result containing stream states, degrees of
freedom, residuals, warnings, and execution order.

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

