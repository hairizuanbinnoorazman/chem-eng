# ADR 0001: Keep the first calculation core dependency-free

- Status: Accepted
- Date: 2026-06-20

## Context

The simulator will eventually use mature packages for units, validation,
thermodynamics, and APIs. The first material-balance kernel needs a stable domain
boundary and must run in minimal classroom and contributor environments.

## Decision

The core uses Python standard-library dataclasses and explicit adapters. External
packages will be introduced behind those adapters:

- Pint behind the unit-conversion boundary
- Pydantic at the API/schema boundary
- `chemicals`, `thermo`, and CoolProp behind a thermodynamic-package interface

## Consequences

The current unit set is intentionally small. It is not a replacement for Pint.
The domain model and solver can be tested without network access or binary
dependencies.

