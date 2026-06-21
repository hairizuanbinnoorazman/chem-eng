# ADR 0006: Use a local-first FastAPI and React application

- Status: Accepted
- Date: 2026-06-20

## Decision

Expose the versioned project model through Pydantic and FastAPI, persist local
projects in SQLite, and build the browser workspace with React, TypeScript, and
React Flow. Keep framework models at the application boundary; the calculation
engine continues to accept domain objects and versioned JSON.

The development client proxies `/api` to FastAPI. A production web build is
served by FastAPI when `web/dist` exists. The application remains usable on a
single computer without cloud accounts or external property-data requests.

## Consequences

The first web release supports project/example selection, visual editing,
unit-parameter forms, save/load/export, guided tutorial steps, equation and
provenance inspection, solver errors, and result tables. Node positions are a
client concern and are not yet persisted in schema 1.0.
