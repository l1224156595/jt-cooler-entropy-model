# Baki Friction-Correlation Check

## Literature Check

Baki's thesis and 2019 paper make two separate points:

1. Many earlier JT cooler models used a friction correlation derived for a Darcy-style momentum equation together with a Fanning-style momentum equation. This makes the tube-side pressure drop about four times too large.
2. For the shell-side return flow, Baki suggests using the Collins tubing friction correlation because the shell-side passage is closer to an annulus filled with helically wound fins than to a set of straight channels.

The 2018 thesis explicitly says the Collins tubing correlation is suggested "for the first time in JT cooler heat exchanger analysis." The 2019 paper states the same modeling change more cautiously as "use of Collins tubing friction correlation for the shell side."

## Tube-Side Fanning Correction

Old Ng/Liu-style tube-side correlation:

```text
f_tsf = 0.184 Re^-0.2 (1 + 3.5 dci / dhel)
```

Baki's Fanning-consistent tube-side correlation:

```text
f_tsf = 0.046 Re^-0.2 (1 + 3.5 dci / dhel)
```

Numerical check at Ng case 1 inlet Reynolds number:

| Quantity | Value |
|---|---:|
| `Re` | about 60,294 |
| Old `f` | 0.026467 |
| Corrected `f` | 0.006617 |
| Coefficient-only pressure-drop reduction | 75.0% |

Baki Table 3.6 / Baki 2019 Table 2 gives:

| Case | Tube-side pressure drop |
|---|---:|
| Reference study | 103.22 bar |
| Modification 1 | 20.08 bar |
| Reduction | 80.5% |

The difference between the coefficient-only 75.0% and Baki's 80.5% is expected because the full model also changes the outlet pressure, density, and temperature fields after the pressure-drop correction.

## Shell-Side Collins Correlation

Old straight-channel-style shell-side friction:

```text
f_ssf = 0.184 Re^-0.2
```

Baki's Collins tubing shell-side friction:

```text
f_ssf = 0.476 Re^-0.2
```

Ratio:

```text
0.476 / 0.184 = 2.587
```

Baki table check:

| Case | Shell-side pressure drop |
|---|---:|
| Modification 1 & 2 | 0.106 bar |
| Modification 1, 2 & 3 | 0.283 bar |
| Ratio | 2.670 |

This matches the Collins-correlation coefficient ratio well.

## Conclusion

Baki's correction is not merely a small empirical tuning. It changes the model in two structurally important ways:

- tube side: fixes the Darcy/Fanning mismatch by replacing `0.184` with `0.046`, reducing tube-side pressure drop by about 80% in the coupled model;
- shell side: replaces the straight-channel-style shell friction with the Collins tubing correlation, increasing shell-side pressure drop by about 2.6-2.7 times.

For our Python model, the next clean step is to add an explicit friction convention switch:

- `liu_ng_legacy`: tube `0.184`, shell `0.184`;
- `baki_corrected`: tube `0.046`, shell `0.476`.

This will let us compare Liu reproduction and physically corrected prediction without mixing the two model definitions.
