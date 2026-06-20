# ADR 0003: Persist versioned domain JSON

- Status: Accepted
- Date: 2026-06-20

## Decision

Project files use explicit JSON with `schema_version: "1.0"`. Python objects are
not serialized directly.

## Consequences

The future web client and API can share the format. Schema migrations must be
implemented before introducing a breaking format change.

