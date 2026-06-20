# Deferred concerns and ticket candidates

These items are intentionally outside the implemented material-balance slice.
They should become tracked tickets before their dependent phases begin.

## Product and legal

1. **Choose the repository license.** `pyproject.toml` currently states that the
   decision is pending. Evaluate Apache-2.0 versus GPL-3.0 and compatibility
   with future thermodynamic dependencies.
2. **Create a dependency/data license register.** Review redistribution rights
   for every bundled property value and correlation. NIST SRD data must not be
   bulk-copied without a licensing determination.
3. **Choose the initial curriculum and component set.** The first 20 compounds
   should follow actual course exercises rather than an arbitrary broad list.

## Engineering

4. **Replace the small unit adapter with Pint.** Preserve the current SI domain
   boundary and add mass-flow/composition bases.
5. **Add formal JSON Schema/Pydantic models.** Generate client types and API
   documentation from one contract.
6. **Define disconnected-product semantics.** The first solver requires every
   material port to be connected. A UI may need intentionally unconnected draft
   flowsheets before solve time.
7. **Improve degrees-of-freedom analysis.** The current report covers explicit
   unit specifications. Energy balances, phase equilibrium, reactions, and
   equation rank require equation/variable-level analysis.
8. **Implement recycle solving.** Add tear-stream selection, convergence
   criteria, Wegstein acceleration, iteration traces, and failure diagnostics.
9. **Add thermodynamic state and energy balances.** Mixer temperature is not
   inferred when inlet temperatures differ; this is deliberately reported
   rather than approximated.
10. **Add mass basis and molecular-weight data.** The current kernel is molar
    only and does not yet load the curated chemical catalog.
11. **Add property-based/fuzz testing.** Generate random normalized
    compositions and flowsheets to check conservation and serialization.
12. **Add API, database, and web editor.** Keep these as consumers of the core
    rather than importing framework types into it.

## Numerical quality

13. **Build independently reviewed reference cases.** Current golden cases
    exercise software conservation logic; they are not yet a reviewed
    thermodynamics validation suite.
14. **Define tolerance policy by calculation type.** Material balances have
    initial tolerances; flash and energy calculations need separate,
    scale-aware criteria.
15. **Add source/sink boundary balance reporting.** Internal units report
    conservation residuals. A separate overall-flowsheet boundary report will
    be more useful for students.

