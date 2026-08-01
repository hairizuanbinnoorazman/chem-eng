# Numerical tolerance policy

OpenPlant evaluates every conservation residual against both an absolute and a
relative tolerance. A residual passes when either threshold passes:

```text
absolute error <= absolute tolerance
or
absolute error / max(|input|, |output|, absolute tolerance) <= relative tolerance
```

| Calculation | Absolute tolerance | Relative tolerance |
|---|---:|---:|
| Total molar flow | `1e-10 mol/s` | `1e-8` |
| Component molar flow | `1e-10 mol/s` | `1e-8` |
| Energy rate | `1e-6 W` | `1e-7` |

The looser relative energy tolerance accounts for enthalpy correlations and
iterative PH flash calculations. Absolute thresholds prevent insignificant
round-off near zero from producing a large normalized residual.

Every serialized residual contains the tolerance applied to it. The solve
result also publishes the complete `tolerance_policy` so clients can explain
pass/fail decisions without duplicating engine constants.

Flash convergence tolerances are algorithm-specific and appear in each flash
convergence report. They are intentionally separate from conservation
tolerances.
