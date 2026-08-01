# Thermodynamic support matrix

| Method | Components | Phase/range | Validation status |
|---|---|---|---|
| Constant-Cp ideal enthalpy | Built-in catalog plus project-supplied constants | Ideal gas or incompressible liquid; catalog records nominal 273.15–500 K | Golden heater, mixer, pump, and valve balances |
| Antoine vapor pressure | Water, methanol, ethanol, acetone, benzene, toluene | Component-specific ranges enforced in code | Pure-water atmospheric boiling point regression |
| Raoult-law TP/PH flash | Mixtures whose components all have supported Antoine and enthalpy data | Shared Antoine range; ideal liquid and ideal vapor assumptions | Material/energy conservation and ethanol-water regression cases |
| First-order CSTR/PFR | One irreversible reaction with user-supplied stoichiometry and a first-order rate constant | Steady state, isothermal, constant density/volumetric flow; optional user-supplied heat of reaction | Analytical Damköhler-number regression and reaction-adjusted material/energy balances |
| Peng–Robinson vapor root | Methane, ethane, propane, n-butane, carbon dioxide | Single vapor compressibility and fugacity coefficients | Methane 300 K, 5 MPa regression; mixture flash not yet supported |

These ranges are implementation support claims, not guarantees of engineering
accuracy. Strongly non-ideal liquids and near-critical flash calculations are
outside the current validated set.
