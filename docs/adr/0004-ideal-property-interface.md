# ADR 0004: Start energy balances with an ideal-property interface

- Status: Accepted
- Date: 2026-06-20

## Context

Energy-balance teaching cases need transparent enthalpy methods before a broad
third-party property package is introduced. Property implementations must remain
replaceable and must report provenance.

## Decision

Use a thermodynamic-package boundary with constant heat capacities referenced
to 298.15 K for the first energy models. Support ideal gas and incompressible
liquid states. Report the package, method, source category, license category,
and validity range in unit calculations.

## Consequences

The model is inspectable and deterministic but deliberately unsuitable for
phase change, strong non-ideality, or design work. Phase-equilibrium methods
will extend the same package boundary.
