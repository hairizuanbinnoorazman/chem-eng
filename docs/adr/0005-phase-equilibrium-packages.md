# ADR 0005: Add Raoult-law flash before broader non-ideal models

- Status: Accepted
- Date: 2026-06-20

## Decision

Implement bounded Antoine vapor-pressure calculations, Raoult-law bubble/dew
points, Rachford–Rice TP flash, and enthalpy-consistent PH flash as the first
phase-equilibrium package. Expose deterministic convergence reports and reject
missing or out-of-range property data. Provide Peng–Robinson through the same
package hierarchy for a deliberately limited light-component support set.

## Consequences

The flash separator is appropriate for transparent introductory examples. It
does not claim accuracy for strongly non-ideal liquid mixtures. Peng–Robinson
currently exposes vapor compressibility for contract testing; full fugacity
flash validation remains required before broadening its support matrix.
