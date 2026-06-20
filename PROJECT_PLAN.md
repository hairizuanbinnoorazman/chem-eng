# Open Chemical Process Simulator — Project Plan

## 1. Product goal

Build an open, browser-based chemical process simulator for students. The first
release will teach and solve steady-state material and energy balances while
making the underlying equations, assumptions, degrees of freedom, and numerical
results visible.

The initial target is not feature parity with Aspen HYSYS. The target is a
small, trustworthy simulator that can model an introductory flowsheet such as:

> Feed → heater → flash separator → vapor and liquid products

Success means a student can construct that flowsheet, solve it, inspect every
balance, and understand why the answer is valid or why the model is
underspecified.

## 2. Product principles

1. **Teaching before feature count.** Show equations, units, assumptions,
   residuals, and solver messages instead of hiding them behind a “Run” button.
2. **Correctness before visual polish.** The calculation engine must be usable
   and testable without the graphical interface.
3. **Traceable data.** Every physical-property value must retain its source,
   correlation, valid range, units, and retrieval date/version.
4. **Explicit model limitations.** Warn when a property correlation is missing,
   extrapolated, or unsuitable for the selected system.
5. **Open interfaces.** Keep thermodynamic packages and unit operations
   replaceable. Use CAPE-OPEN concepts as architectural guidance, but postpone
   full CAPE-OPEN interoperability.

## 3. MVP scope

### Included

- Browser-based flowsheet editor
- Projects that can be saved, loaded, duplicated, and exported as JSON
- Steady-state, non-reactive simulation
- Material streams containing 1–10 conventional components
- SI calculation basis with selectable display units
- Molar and mass flow, temperature, pressure, composition, vapor fraction,
  enthalpy, and phase flow results
- Unit operations:
  - Material source and sink
  - Mixer
  - Splitter
  - Heater/cooler
  - Pump
  - Valve
  - Two-phase flash separator
- Energy streams and calculated/specified heat duty or shaft work
- Thermodynamic methods:
  - Ideal gas and incompressible ideal liquid
  - Raoult's-law vapor-liquid equilibrium
  - Peng–Robinson equation of state for a deliberately limited set of
    non-polar/light-hydrocarbon examples
- TP, PH, and vapor-fraction flash calculations
- Degrees-of-freedom analysis at unit and flowsheet level
- Equation and balance inspector
- Convergence diagnostics and mass/energy residual reporting
- Curated tutorial examples with expected answers

### Explicitly excluded from the MVP

- Dynamic simulation
- Chemical reactions
- Electrolytes, solids, polymers, petroleum assays, and pseudo-components
- Rigorous distillation columns
- Heat-exchanger sizing or detailed pressure-drop hydraulics
- Plant economics, equipment costing, controls, optimization, and safety studies
- User-defined code execution
- Multi-user real-time collaboration
- Full HYSYS file compatibility

These exclusions are important. Each is a major numerical or domain project,
not a minor UI feature.

## 4. Recommended architecture

### Technology choice

- **Calculation engine:** Python 3.12+
- **API:** FastAPI with Pydantic schemas
- **Numerics:** NumPy and SciPy
- **Units:** Pint
- **Initial property/data layer:** `chemicals` and `thermo`, wrapped behind our
  own stable interfaces
- **Optional high-accuracy pure-fluid provider:** CoolProp
- **Database:** PostgreSQL in deployment; SQLite for local development
- **Web client:** TypeScript, React, and a node-based diagram library such as
  React Flow
- **Background jobs:** start in-process; add a queue only when solve duration or
  concurrency requires it
- **Packaging:** Docker Compose for local and hosted deployments

Python is the pragmatic first choice because its thermodynamics, optimization,
units, API, and educational-notebook ecosystems are mature. The engine must not
couple its domain objects to FastAPI, React, or a particular third-party
thermodynamic package.

### Logical components

```text
Web editor
    |
Versioned JSON API
    |
Simulation application service
    |
Flowsheet graph ── Unit-operation models ── Sequential modular solver
    |                         |
    └──────── Thermodynamic package interface
                              |
                  Property correlations and data catalog
```

### Core domain objects

- `ChemicalComponent`
- `PropertySource` and `PropertyCorrelation`
- `ThermodynamicPackage`
- `MaterialState`
- `MaterialStream` and `EnergyStream`
- `UnitOperation`, `Port`, and `Parameter`
- `Flowsheet`
- `Equation`, `Variable`, and `Specification`
- `SolveResult`, `Residual`, `Warning`, and `IterationTrace`

Persist projects as versioned domain JSON, not serialized Python objects. A
schema version and migration mechanism are required from the first release.

## 5. Numerical strategy

### First solver

Use a **sequential modular** steady-state solver:

1. Validate graph connectivity and component consistency.
2. Calculate degrees of freedom.
3. Determine execution order for an acyclic flowsheet.
4. Solve each unit operation using its inlet states and specifications.
5. Recalculate stream properties through the thermodynamic package.
6. Report normalized component, total-mass, and energy residuals.

The first milestone should reject recycle loops clearly. Add recycle support
after acyclic flowsheets are reliable, using tear streams and acceleration
methods such as Wegstein, followed by a Newton method if justified.

### Thermodynamics progression

1. Constant/temperature-dependent heat capacities for ideal phases
2. Antoine vapor-pressure correlations with valid-range checks
3. Raoult's-law bubble/dew and TP flash
4. Enthalpy-consistent PH flash
5. Peng–Robinson fugacity coefficients and mixture flash
6. Activity-coefficient models only after validation datasets are established

Every flash routine needs:

- Bounded inputs and physical feasibility checks
- Deterministic tolerances
- Iteration limits
- A structured convergence report
- Tests for single-phase limits, near-critical conditions, and missing data

## 6. Chemical and thermodynamic data strategy

There is no single unrestricted public database that supplies all reliable
process-simulation data. Chemical identity data and thermodynamic model
parameters are separate concerns.

### Recommended sources

| Source | Good use | Important limitation |
|---|---|---|
| PubChem | Names, synonyms, formulae, molecular weights, structures, identifiers | Not a complete process-thermodynamics database |
| CAS Common Chemistry | Identity and CAS-related lookup for common substances | Terms and redistribution rights must be checked before bundling data |
| NIST Chemistry WebBook | High-quality thermochemical and thermophysical reference data | NIST SRD content is copyrighted; do not bulk-copy or redistribute without a licensing review |
| NIST ThermoML | Machine-readable experimental thermodynamic datasets | Coverage varies; parsing and data-quality selection are substantial work |
| ChEDL `chemicals` | Openly published constants, correlations, and local data for many compounds | Values come from multiple sources; provenance and suitability still need review |
| ChEDL `thermo` | Flash calculations, property packages, and phase equilibrium | Must be wrapped and independently validated for supported use cases |
| CoolProp | High-accuracy pure/pseudo-pure fluid and selected mixture properties | Limited component coverage relative to a general process simulator |
| Clapeyron.jl | Broad modern equation-of-state research and a useful reference implementation | Julia integration adds deployment complexity if used in the first version |
| DIPPR 801 | Industry-grade evaluated property data | Commercial/licensed; unsuitable as the open default database |

### Data policy

- Start with a **curated educational component set** of approximately 20
  compounds: water, nitrogen, oxygen, carbon dioxide, hydrogen, methane, ethane,
  propane, n-butane, i-butane, n-pentane, methanol, ethanol, acetone, benzene,
  toluene, ethylene, propylene, ammonia, and one or two additional course-driven
  compounds.
- Store canonical identity using an internal UUID plus InChIKey; treat CAS RN,
  names, and formulae as identifiers/aliases rather than primary keys.
- For every property record store:
  - Value or equation coefficients
  - Units and basis
  - Temperature/pressure validity range
  - Source citation and license category
  - Quality/status: evaluated, experimental, estimated, or user-supplied
  - Importer version and import date
- Never silently choose among conflicting values. Define a documented source
  priority and expose the selected method to the user.
- Do not use forums as authoritative property sources. Forums are useful for
  discovering references and test cases, not for populating the production
  database.
- Add user-supplied components later, with explicit warnings and project-local
  storage.

## 7. Educational experience

The differentiator from general simulation software should be inspectability:

- A degrees-of-freedom panel: unknowns, equations, and specifications
- A component-balance table for every unit
- An energy-balance expansion showing enthalpy terms and duty/work
- Unit-aware inputs with dimensional-error messages
- Property method cards: equation, coefficients, source, and valid range
- Solver trace: iteration number, residual norm, and failure reason
- “What is missing?” guidance for underspecified models
- “What assumption was used?” labels for ideality, phase, pressure drop, and
  heat loss
- Tutorial mode with guided tasks and locked complexity levels
- Exportable calculation report for coursework

## 8. Delivery roadmap

Durations assume one strong full-time developer with periodic review by a
chemical-engineering subject-matter expert. A student team should plan for
longer.

### Phase 0 — Foundation and reference cases (2 weeks)

- Choose project name and open-source license
- Add architecture decisions, contribution guide, coding standards, and CI
- Define JSON schemas, unit conventions, tolerances, and error taxonomy
- Create 15–20 hand-calculated reference problems
- Establish dependency and data-license register

**Exit criterion:** reference cases and data provenance rules are approved
before simulator code becomes authoritative.

### Phase 1 — Material-balance kernel (3–4 weeks)

- Implement components, streams, ports, flowsheet graph, and specifications
- Implement source, sink, mixer, and splitter
- Add unit conversion, dimensional validation, and degrees-of-freedom checks
- Build CLI or Python API before any visual editor
- Verify component and overall balances

**Demo:** two feeds mix and split into products with transparent balance tables.

### Phase 2 — Energy balances and ideal properties (3–4 weeks)

- Implement ideal-phase enthalpy models and reference states
- Add energy streams, heater/cooler, pump, and valve
- Add heat duty/work specifications and adiabatic options
- Report energy residuals and property-method provenance

**Demo:** calculate heater duty and pump work for a simple process.

### Phase 3 — Phase equilibrium and flash separator (4–6 weeks)

- Implement vapor pressure, bubble/dew points, and Raoult TP flash
- Implement PH flash and two-phase separator
- Add Peng–Robinson behind the same thermodynamic interface
- Validate against textbooks and at least one independent simulator

**Demo:** feed → heater → flash → vapor/liquid products.

### Phase 4 — First web application (4–6 weeks)

- Build project/component selection screens
- Build drag-and-connect flowsheet editor
- Add property forms, result tables, equation inspector, and error display
- Add save/load/export and a guided tutorial
- Add accessibility and keyboard navigation

**Exit criterion:** a new student can complete the flash example without
developer assistance.

### Phase 5 — Reliability and public beta (3–5 weeks)

- Golden-case regression suite and property-package contract tests
- Fuzz/property-based tests for balances and unit conversion
- Security review, rate limits, backups, and telemetry with privacy controls
- Documentation, contributor setup, issue templates, and hosted beta
- Classroom trial and structured feedback

### Post-MVP candidates

Prioritize from classroom evidence:

1. Recycle loops and convergence tools
2. Stoichiometric/conversion reactors
3. Heat exchangers with two material sides
4. Shortcut distillation
5. NRTL/UNIQUAC/UNIFAC
6. Rigorous columns
7. Dynamic simulation and controls
8. Optimization, costing, and lifecycle/environmental metrics

## 9. Validation requirements

The principal project risk is producing plausible but wrong answers. Validation
is therefore a product feature.

- Unit tests for each equation and correlation
- Contract tests that every property package must pass
- Golden tests from textbooks with derivations retained in the repository
- Cross-checks against CoolProp, DWSIM, or another independent implementation
- Conservation tests for every unit operation
- Round-trip tests for project JSON and unit conversions
- Regression tests for every reported numerical bug
- Published support matrix listing tested components, phases, models, and ranges

Suggested numerical acceptance for ordinary educational cases:

- Component material residual: relative error ≤ `1e-8`
- Energy residual: relative error ≤ `1e-7`
- Cross-simulator property comparisons: case-specific tolerances documented
  rather than one universal threshold

## 10. Main risks and controls

| Risk | Control |
|---|---|
| Scope expands toward HYSYS parity | Enforce MVP exclusions and one demonstrator flowsheet |
| Incorrect or inconsistent property data | Curated component set, provenance, valid ranges, and independent checks |
| Third-party library behavior leaks into project format | Internal interfaces and adapters |
| Solver failures are opaque to students | Structured diagnostics, residuals, and equation inspector |
| Data redistribution violates terms | License register and legal review before bundling each dataset |
| UI development outruns scientific correctness | CLI/core milestones precede flowsheet editor |
| Numerical convergence degrades with recycle/complexity | Delay recycle and simultaneous solving until acyclic cases are stable |
| Project becomes a black box like commercial tools | Treat educational explanations as acceptance criteria |

## 11. Initial backlog

The first implementation sprint should create:

1. Monorepo structure for `engine`, `api`, `web`, `data`, `examples`, and `docs`
2. Architecture decision records for language, solver style, units, persistence,
   and property-provider boundaries
3. Versioned schemas for component, stream, unit operation, flowsheet, and solve
   result
4. A 10-component seed catalog with full provenance
5. Source, mixer, splitter, and sink calculations
6. Degrees-of-freedom and conservation checks
7. Five golden material-balance examples
8. CI for linting, type checking, unit tests, and generated documentation

Do not begin with the graphical flowsheet editor. A tested engine and a
serializable model provide the stable foundation the UI needs.

## 12. Decisions needed before implementation

- Project license: Apache-2.0 is a strong default for permissive reuse with an
  explicit patent grant; GPL-3.0 is appropriate if derivative openness is a
  firm requirement.
- Deployment target: public hosted service, self-hosted classroom server, local
  desktop package, or a combination.
- First curriculum target: introductory balances, thermodynamics, or process
  design. This determines the examples and acceptable thermodynamic complexity.
- Whether third-party GPL code will be studied only, called as a separate
  program, or incorporated. This has licensing consequences.
- Required offline behavior, especially for institutions with limited internet
  access.

## 13. Research references

- DWSIM repository: https://github.com/DanWBR/dwsim
- IDAES documentation: https://idaes-pse.readthedocs.io/en/stable/
- CAPE-OPEN specifications: https://www.colan.org/specifications/
- NIST Chemistry WebBook: https://webbook.nist.gov/chemistry/
- NIST ThermoML: https://trc.nist.gov/ThermoML/
- PubChem PUG REST: https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest
- CAS Common Chemistry: https://commonchemistry.cas.org/
- ChEDL chemicals: https://github.com/CalebBell/chemicals
- ChEDL thermo: https://github.com/CalebBell/thermo
- CoolProp: https://coolprop.org/
- Clapeyron.jl: https://clapeyronthermo.github.io/Clapeyron.jl/stable/
- DIPPR 801: https://www.aiche.org/dippr/events-products/801-database

