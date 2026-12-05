# Memo — boosted-wallet benchmark (COMPLETE, 177s << 8min cap)

Date: 2026-12-05. Protocol frozen in `protocol_tree.md` before scoring.
Local cache only; retrospective; no SOTA claim. Reuses
peer_factor_robustness fits/coverage/matched rows verbatim.

## Setup verified

- Panels: june15 (May1+ train, 15 names, 29 test days), oct17 (17
  names, 37d), oct9 (9 names, 37d) — separate, never pooled.
- Rows: matched peer-study rows; identical paired test rows across
  Ridge/Tree verified (row-count spread per name-model = 0).
- Tuning: val = last ~20% pretest (june May25–31; oct Sep25–Oct11),
  15-min label purge before val; peer PCA refit pre-val for tuning,
  full-pretest PCA (=peer_fit pkl) for final. Grid 2x2 frozen
  (leaf{7,15} x minleaf{50,150}, lr .05, iter 100, no early stop).
  Selection = equal-name val MSE per variant; test never touched
  for selection.
- Selected: june T=(15,50) TU=(15,50); oct17 same; oct9 T=(15,50)
  TU=(7,50). Ridge val MSE ~2-5x tree val MSE on all panels.

## Results — equal-name relMSE %, 3d block CI (neg = first model better)

### june15
| contrast | point | 95% CI |
|---|---|---|
| T_vs_R (tree vs ridge) | **−24.74** | [−29.74, −19.33] |
| TU_vs_T (U in tree) | +0.67 | [−0.20, +1.60] ns |
| RU_vs_R (U in ridge) | +0.16 | [−0.70, +1.13] ns |
| TU_vs_RU | −24.43 | [−29.23, −19.02] |

### oct17
| contrast | point | 95% CI |
|---|---|---|
| T_vs_R | −4.07 | [−16.75, +8.90] ns (wide) |
| TU_vs_T | −0.58 | [−1.47, +0.32] ns |
| RU_vs_R | −0.91 | [−1.03, −0.73] sig |
| TU_vs_RU | −3.73 | [−16.38, +8.80] ns |

### oct9
| contrast | point | 95% CI |
|---|---|---|
| T_vs_R | −5.35 | [−16.05, +5.75] ns (wide) |
| TU_vs_T | +0.07 | [−0.88, +1.14] ns |
| RU_vs_R | −1.02 | [−1.12, −0.85] sig |
| TU_vs_RU | −4.45 | [−14.44, +5.86] ns |

## Findings

1. **Trees >> ridge on no-U features**: point estimates −24.7% (june,
   CI excludes 0), −4.1%/−5.3% (oct panels, CIs include 0 — high
   cross-name variance). Trees capture nonlinear vol dynamics ridge
   cannot.
2. **U does NOT improve the tree**: TU_vs_T ≈ 0 everywhere (+0.67,
   −0.58, +0.07; all CIs include 0). The tree appears to extract the
   wallet-activity signal from XP+F alone — consistent with U's gain
   being largely redundant given flexible fit + peer factor.
3. Ridge+U still helps (RU_vs_R = peer-study B exactly: −0.91/−1.02
   oct, +0.16 june) — the linear model NEEDS U; the tree doesn't.
4. June: trees massively better than ridge (+U irrelevant) yet the
   absolute level still reflects June's weak predictability — tree
   T_vs_R compares learners on same rows, not vs naive.

## Limitations

- Retrospective; tiny grid (4 combos); single seed; HGB defaults
  otherwise; MSE-only; ~20% val block is in-sample-period tuning.
- oct17/oct9 share test dates; june uses different period — three
  separate statements, not one.
- Tree gains on oct panels have wide CIs (per-name heterogeneity —
  check per_name_tree CSVs; KIOXIA-type names drive tails).
- Val selection used equal-name val MSE; common-setting sensitivity
  in val_crit CSVs (l15_s50 won 5/6 variant-panels).
- T_vs_R compares learners on XP+F only — trees' advantage may
  partly reflect feature nonlinearity already priced into F.

## Artifacts

`out/preds_tree_{panel}.parquet` (~1.6M rows), `out/val_preds_*.parquet`,
`out/{metrics,per_name,loo}_tree_*.csv`, `out/val_crit_*.csv`,
`protocol_tree.md`, `run_tree.py`+log (177s), `metrics_tree.py`,
`tree_lib.py`, `test_tree.py`, `run_all.sh`, this memo.
