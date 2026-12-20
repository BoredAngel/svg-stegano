#figure(
  table(
    columns: (2.0fr, 1.2fr, 1.2fr, 1.4fr),
    align: (left, center, center, center),
    table.header([*Security / Steganalysis Check*], [*Theoretical / Target*], [*Observed*], [*Notes*]),
    [Clean icons ($N=315$)], [Rule-of-3 $<= 0.95%$], [0/315], [Bias sanity check],
    [Wrong-key icons], [Rule-of-3 $<= 1.44%$], [0/208], [Random wrong key],
    [Tier 0 MC ($N=10, 10^6$ trials)], [$<= 8.4 times 10^(-5)$], [8.40e-05], [0 bit errors ($tau_H=20$)],
    [Tier 0 MC ($N=20, 10^6$ trials)], [$<= 1.6 times 10^(-5)$], [1.60e-05], [4 bit errors ($tau_H=36$)],
    [RS(15,11) random $p_"RS"$ (0 er / 4 er)], [0.364 / 1.000], [0.368 / 1.000], [50k random words],
    [Truncated tag $t=20$ ($H=1040$)], [9.91e-04], [1.00e-03], [$10^6$ MC trials],
    [RQ8 LSD $chi^2$ (Regime A, decimal)], [Clean vs. svgwm], [$p=4.17e-168$], [Decimal grid],
    [RQ8 LSD $chi^2$ (Regime B, integer)], [0% fractional], [0.0% vs. 48.6% (B0)], [$p=0$],
  ),
  caption: [FPR Validation, Truncated-Tag Scaling, and RQ8 Trailing-Digit Steganalysis Summary.],
) <tab:security-steganalysis>
