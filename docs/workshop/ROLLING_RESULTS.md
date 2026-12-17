# Rolling calibration · experiment record

[Commands and audit](ROLLING.md) · [Detailed results](../../network_study/rolling/results/) · [Paired effects](../../network_study/rolling/results/overview/effects.csv) · [Verification](../../network_study/rolling/results/checks/checks.csv)

## What changed with weekly refits?

Wallet activity improved 15-minute volatility forecasts with Ridge in both
October cohorts. June also showed a smaller benefit when contracts received
equal weight. The pooled June interval still includes zero. There was no
consistent incremental benefit from network topology or from adding wallets
to the tuned tree. These are relative forecast errors on perpetual contracts.

![Matched static and rolling estimates with 95% block intervals](../../network_study/rolling/results/overview/effects.png)

### Main comparison · 15-minute volatility

All numbers below are **percent changes in MSE**. Negative favors the added
information. Each contract has equal weight. Brackets contain 95% paired
three-day block intervals. The static and rolling columns use the same
forecast observations and the same chronological Ridge tuning rule.

| Panel | Scored bins across names | Wallets, static | Wallets, rolling | Improved | Wallets after PCA, rolling | Network after wallets, rolling |
|---|---:|---:|---:|---:|---:|---:|
| Oct 12–Nov 17, original 17 | 181,084 | −1.06 | −1.06 [−1.29, −0.54] | 17/17 | −0.78 [−1.04, −0.26] | +0.05 [−0.17, +0.22] |
| Oct 12–Nov 17, additional 9 | 95,868 | −0.91 | −1.16 [−1.34, −0.88] | 9/9 | −0.95 [−1.08, −0.78] | −0.28 [−0.54, +0.07] |
| June, 15 names, 29 dates | 125,220 | +0.72 | −0.41 [−0.58, −0.20] | 13/15 | −0.31 [−0.47, −0.14] | +0.25 [−0.004, +0.56] |

- **Pooling matters.** Pooling the squared errors across rows gives wallet
  effects of −1.20%, −1.24% and −0.25% in table order. The last interval is
  [−0.63%, +0.20%]. Larger-error contracts have more influence on this ratio.
- **Shared volatility accounts for part of the gain.** Adding PC1 changed
  the wallet effect by +0.28 [0.13, 0.52], +0.21 [0.05, 0.32] and +0.10
  [0.02, 0.17] percentage points respectively. These paired differences
  measure attenuation under a control, with no causal interpretation.
- **The effect of refitting differs across cohorts.** Comparing the same
  market-plus-wallet model under rolling versus static training gives
  −0.11% [−0.92, +1.10], −2.41% [−3.85, −1.01] and −1.65% [−2.61, −0.87].
  These contrasts differ from the wallet-versus-market comparisons above.
- **June deserves caution.** SKHX's wallet-related error increase fell
  from +17.93% static to +1.58% rolling. Removing any one contract leaves
  a June equal-weight effect between −0.55% and −0.35%. With alpha fixed
  at 10, the June wallet effect is −0.34% using rolling windows and −0.36%
  using expanding histories. Weekly recalibration therefore also helps
  recover the wallet signal when earlier observations are retained.
- **Network effects vary.** Nine of the original 17, three of the additional
  nine and five of the June 15 improved with the network. The headline
  intervals all include zero. The rolling experiment measures predictive
  value beyond wallets. Only the original study tested scrambled edges.

### Five-minute log returns

The rolling Ridge estimates below are small deteriorations. Even the
market-only pooled R² values were negative. There is no evidence here
that wallet features help predict the next five-minute log return.

| Panel | Rows | Market R², pooled | Adding wallets, equal-contract MSE change | Adding network after wallets |
|---|---:|---:|---:|---:|
| Original 17 | 181,118 | −0.00365 | +0.072% [0.035, 0.145] | +0.077% [0.041, 0.115] |
| Additional 9 | 95,886 | −0.00803 | +0.119% [0.058, 0.187] | +0.062% [0.017, 0.102] |
| June, 15 names | 125,250 | −0.00416 | +0.119% [0.072, 0.176] | +0.078% [0.041, 0.133] |

### Tuned trees · 15-minute volatility

For continuity with the tuned-tree experiment, both learners include
peer PC1 and the reference Ridge uses alpha 10. All rows use weekly
refits. A different model comparison appears in the fixed workshop run.

| Panel | Tree vs Ridge without wallets | Adding wallets to the tree |
|---|---:|---:|
| Original 17 | −3.37 [−14.84, +7.65] | −1.06 [−3.04, +0.62] |
| Additional 9 | −8.68 [−15.39, −2.54] | −0.38 [−0.90, +0.31] |
| June, 15 names | −24.85 [−29.99, −18.77] | +0.35 [−0.28, +1.09] |

The tree advantage is clear in June and on the additional nine under this
protocol. The interval on the original 17 is wide. No wallet-on-tree
interval excludes zero. This is compatible with trees capturing some of
the same variation through market and peer data. It does not identify
the mechanism.

The [original fixed tree specification](../../network_study/rolling/results/oct17/workshop/contrasts.csv)
used 200 rounds, 31 leaves and no peer factor. On the original 17,
rolling market-only trees versus Ridge gave −0.87% [−13.30, +14.96].
Wallets changed tree MSE by −2.02% [−4.50, +0.92]. Networks raised it
by +2.99% [+0.86, +14.35]. All models within this comparison share the
same samples. Relative to the peer-controlled experiment, the absence of
a three-bin peer-history requirement admits two extra training rows per
contract at the static fit and the first two rolling fits. All test rows
are identical.

### Replaying the historical Ridge comparison

| Original source and aggregation | Scored rows | Archived | Recomputed |
|---|---:|---:|---:|
| [17-name workshop, pooled](../../network_study/rolling/results/oct17/legacy/legacy.csv) | 177,735 | −1.094560% | −1.094560% |
| [Nine-name holdout, equal](../../network_study/rolling/results/oct9/legacy/legacy.csv) | 95,868 | −1.469645% | −1.469645% |
| [Corrected May-only training, equal](../../network_study/rolling/results/june15/legacy/legacy.csv) | 125,220 | +0.320744% | +0.320862% |

The October estimates agree to better than 0.000001 percentage points.
June's difference is localized to AMZN (+0.001764 percentage points
per contract). Rechecking all its trade IDs found no collision, and
rebuilding its wallet aggregates over the full period matched the daily
cache to floating-point precision. The remaining source of the difference
is unresolved. Original feature Parquets are absent from Git.

The replay uses historical masks and fixed alpha. The new static runs use
a stricter maturity rule, complete labels, matched rows and, for the main
table, validation-selected alpha. The original 17-name 70% cut was at
16:45 UTC on October 12. The new calendar comparison begins at midnight
for both October panels. Changes between the archive and new static scores
therefore cannot be attributed to refitting.

### Interpretation limits

The two October panels cover the same dates. The June test is retrospective
because the feature recipe was developed on later dates. All bootstrap
intervals are pointwise, conditional on the forecasts and unadjusted for
multiple comparisons. The panels contain only 29 or 37 observed dates.
No trading P&L, underlying stock forecast or overnight effect is inferred.
