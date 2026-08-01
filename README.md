# OpenPlant

OpenPlant is an open chemical-process simulator intended for teaching. It now
includes a tested calculation engine, versioned FastAPI service, SQLite project
store, and React/TypeScript flowsheet workspace.

## Simulations available today

OpenPlant can solve any **steady-state, acyclic flowsheet** assembled from the
unit operations below. Every material port must be connected, every source must
specify a material `state`, and every unit must have zero unresolved degrees of
freedom. Units may be chained and branched in any topologically valid order;
recycles are not supported yet.

| Simulation | Unit type | Required specification | What is calculated |
|---|---|---|---|
| Feed stream | `source` | `state` | Molar flow, composition, and available thermodynamic properties |
| Product collection | `sink` | None | Flowsheet product boundary |
| Adiabatic mixing | `mixer` | `inlet_count` (2 or more) | Combined flow/composition and an enthalpy-balanced outlet temperature when property data are available |
| Flow splitting | `splitter` | `outlet_count` (2 or more) and `split_fractions` | Outlet flow rates with unchanged composition and intensive state |
| Heating or cooling | `heater` | Exactly one of `outlet_temperature`, `duty`, or `adiabatic`; optional `outlet_pressure` | Heat duty or outlet temperature from a sensible-energy balance |
| Liquid pumping | `pump` | `outlet_pressure`; optional `efficiency` (defaults to 1) | Incompressible shaft work and outlet state |
| Throttling | `valve` | Lower `outlet_pressure` | Isenthalpic outlet state |
| First-order stirred-tank reaction | `cstr` | `volume`, `rate_constant`, `reactant`, and `stoichiometry`; optional `volumetric_flow` and `heat_of_reaction` | Conversion from `X = kτ/(1+kτ)`, outlet composition, extent, and isothermal duty |
| First-order plug-flow reaction | `pfr` | `volume`, `rate_constant`, `reactant`, and `stoichiometry`; optional `volumetric_flow` and `heat_of_reaction` | Conversion from `X = 1−exp(−kτ)`, outlet composition, extent, and isothermal duty |
| Isothermal flash | `flash` | `outlet_pressure` and `outlet_temperature` | Vapor fraction, vapor/liquid flow rates and compositions, and required duty |
| Adiabatic flash | `flash` | `outlet_pressure` and `adiabatic: true` | Equilibrium temperature, vapor fraction, and vapor/liquid products |
| Duty-specified flash | `flash` | `outlet_pressure` and `duty` | Equilibrium temperature, vapor fraction, and vapor/liquid products |

This currently enables, among other combinations:

- single- and multi-component material balances;
- blending followed by two or more product splits;
- heater/cooler, pump, and valve trains;
- isothermal CSTR and PFR comparisons for one irreversible first-order reaction;
- TP (temperature-pressure) and PH (pressure-enthalpy) vapor-liquid separation;
- larger feed-to-product networks made from any of the operations above.

The Python thermodynamics API also supports calculations that are not yet
represented as flowsheet units:

- pure-component and mixture bubble-point and dew-point temperatures at a
  specified pressure;
- direct Raoult-law TP and PH flash calculations;
- Peng–Robinson vapor-root compressibility factors and fugacity coefficients.

Each flowsheet solve reports stream states, execution order, unit and flowsheet
degrees of freedom, unit and overall-boundary material/energy residuals,
scale-aware tolerances, property provenance, convergence details, warnings, and
structured solver errors.

## Bundled simulations

| Example | Demonstrates | Run from the repository root |
|---|---|---|
| [`two_feed_split.json`](examples/two_feed_split.json) | Water/ethanol feeds, adiabatic mixing, and a two-product split | `.venv/bin/openplant examples/two_feed_split.json` |
| [`heater_pump.json`](examples/heater_pump.json) | Liquid-water heating followed by pressure increase and pump work | `.venv/bin/openplant examples/heater_pump.json` |
| [`ethanol_water_flash.json`](examples/ethanol_water_flash.json) | Ethanol-water Raoult-law TP flash into vapor and liquid products | `.venv/bin/openplant examples/ethanol_water_flash.json` |
| [`cstr_pfr_comparison.json`](examples/cstr_pfr_comparison.json) | Equal-volume first-order CSTR and PFR conversion and heat-duty comparison | `.venv/bin/openplant examples/cstr_pfr_comparison.json` |

All three are also selectable in the browser application.

## Thermodynamic scope and limits

- Constant-heat-capacity ideal-gas and incompressible-liquid properties are
  built in for water, methanol, ethanol, acetone, benzene, toluene, methane,
  ethane, propane, n-butane, nitrogen, oxygen, and carbon dioxide. A project can
  supply the same constant properties for a custom component.
- Raoult-law equilibrium is available for water, methanol, ethanol, acetone,
  benzene, and toluene. Every component in a flash must have Antoine vapor
  pressure and enthalpy data, and the calculation temperature must fall in the
  components' shared correlation range.
- Peng–Robinson vapor properties support methane, ethane, propane, n-butane,
  and carbon dioxide. This is a library-level vapor-root calculation, not a
  Peng–Robinson mixture flash.
- The reactor models assume steady state, constant density/volumetric flow,
  one irreversible first-order reaction, and isothermal operation. Formation
  enthalpies are not yet available. An optional user-supplied
  `heat_of_reaction` enables an isothermal heat-duty balance; otherwise the
  reported duty covers only the sensible enthalpy difference.
- The models are educational and are not design-grade. Non-ideal liquid
  activity coefficients, general kinetics, multiple reactions, solids, columns, heat exchangers, dynamic
  simulation, optimization, and recycle solving are not implemented.

See the detailed [`thermodynamic support matrix`](docs/SUPPORT_MATRIX.md) and
[`numerical tolerance policy`](docs/TOLERANCES.md).

The browser application supports project and example selection, drag-and-connect
editing, unit forms, save/load/export, guided tutorial steps, equations, solver
diagnostics, and result tables. After all conservation checks pass, it explicitly
marks the model as having reached steady state and can download a self-contained,
interactive HTML report containing the plant layout, unit specifications and
equations, calculated stream values, warnings, and balance evidence. Built-in
property methods remain educational and have explicit support limits.

Feed temperature, pressure, and composition are checked as they are edited. For
components supported by the built-in Raoult-law package, the stable liquid,
vapor, or two-phase state and vapor fraction are calculated automatically. The
portal blocks invalid or unsupported feed conditions with the property-model
reason, invalidates stale results after accepted changes, and highlights the
simulation button until the model is rerun.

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
.venv/bin/openplant examples/two_feed_split.json
```

Without installing the console script, the equivalent development command is:

```bash
PYTHONPATH=src python3 -m openplant examples/two_feed_split.json
```

Run all tests and the production build:

```bash
.venv/bin/python -m unittest discover -s tests -v
npm test --prefix web
npm run build --prefix web
```

The command prints the complete JSON solve result described above.

## Project format

Projects use `schema_version: "1.0"` and are validated when loaded. See
the bundled examples for complete, runnable inputs. Input quantities currently
accept:

- molar flow: `mol/s`, `mol/min`, `kmol/s`, or `kmol/h`;
- temperature: `K`, `degC`, `°C`, or `C`;
- pressure: `Pa`, `kPa`, `bar`, or `atm`;
- duty/work: `W`, `kW`, or `MW`;
- reactor volume: `m3` or `L`;
- volumetric flow: `m3/s`, `m3/h`, `L/s`, or `L/min`;
- first-order rate constant: `1/s`, `s^-1`, `1/min`, `min^-1`, `1/h`, or `h^-1`;
- molar enthalpy: `J/mol`, `kJ/mol`, `J/kmol`, or `kJ/kmol`.

## Design

The calculation core has no API, database, or user-interface dependencies.
The FastAPI, SQLite, and React layers consume the same versioned project and
result schemas. Architectural decisions are recorded in [`docs/adr`](docs/adr).

The broader roadmap and research are in [`PROJECT_PLAN.md`](PROJECT_PLAN.md).

## License

OpenPlant is available under the [MIT License](LICENSE).
