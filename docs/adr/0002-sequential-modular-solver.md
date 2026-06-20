# ADR 0002: Start with an acyclic sequential-modular solver

- Status: Accepted
- Date: 2026-06-20

## Context

Steady-state process simulators can use sequential modular or equation-oriented
solution strategies. Recycles and simultaneous thermodynamic calculations add
substantial initialization and convergence complexity.

## Decision

The first solver validates a directed acyclic flowsheet, orders units
topologically, and solves each unit once. Recycle loops are rejected with the
structured error `RECYCLE_NOT_SUPPORTED`.

## Consequences

Simple teaching flowsheets are deterministic and inspectable. Tear-stream
selection, acceleration, and convergence criteria remain future work.

