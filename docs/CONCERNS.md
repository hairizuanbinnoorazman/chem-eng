# Deferred concerns and ticket candidates

These items remain outside the implemented Phase 0–4 slice. They should become
tracked tickets before dependent features broaden the validated support set.

## Product and legal

1. **Choose the expanded curriculum and component set.** The eventual 20-compound
   catalog should follow actual course exercises rather than an arbitrary broad
   list.

## Engineering

2. **Replace the small unit adapter with Pint.** Pint is an installed dependency,
   but the explicit adapter remains in place to preserve the current SI domain
   boundary. Add mass-flow and composition bases during the migration.
3. **Define disconnected-product semantics.** The solver requires every material
   port to be connected. The editor permits draft units, but solve-time guidance
   for intentionally incomplete flowsheets can be more specific.
4. **Improve degrees-of-freedom analysis.** The current report covers explicit
   unit specifications. Equation-rank analysis is still needed as models grow.
5. **Implement recycle solving.** Add tear-stream selection, convergence
   criteria, Wegstein acceleration, iteration traces, and failure diagnostics.
6. **Add mass basis and a larger molecular-weight catalog.** The kernel remains
   molar-first and only the curated teaching property set carries molecular data.
7. **Add property-based/fuzz testing.** Generate random normalized compositions
   and flowsheets to check conservation and serialization.
8. **Persist editor layout.** Node positions are currently a browser concern and
   are not part of project schema 1.0.

## Numerical quality

9. **Build independently reviewed reference cases.** Current golden cases
   exercise software conservation and selected textbook-scale calculations; they
   are not yet a formally reviewed thermodynamics validation suite.
10. **Define tolerance policy by calculation type.** Material, flash, and energy
    calculations need a published scale-aware policy beyond current constants.
11. **Add source/sink boundary balance reporting.** Internal units report
    conservation residuals. A separate overall-flowsheet boundary report will be
    more useful for students.
12. **Broaden Peng–Robinson validation.** Mixture fugacity flash, binary
    interaction parameters, liquid roots, and near-critical cases remain outside
    the supported implementation.
