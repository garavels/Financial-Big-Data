# Equity perpetuals · rolling calibration

## Audit and scope

Base commit `f7d0e36`. The workshop source is [paper.md](paper.md). Neither main
nor the workshop-paper branch contains a workshop PDF. The older course figures
and notebooks are outside this experiment.

- [Validation](../../network_study/validation_summary.md) covers 123 days
  (two warm-up days plus July 20 through November 17, 2026). It counts
  94,011,040 IDs with one buyer and one seller and **three four-row IDs**.
  The 121-day analysis window has 186,985,806 fill rows. The ~8 GB figure
  in [REPRODUCE.md](REPRODUCE.md) describes the original ignored cache.
  A clone contains no Parquets, model files or prediction arrays.
- [Data](DATA.md) and [features.py](../../network_study/features.py) define
  the 17 original contracts, nine additional names, and May–June subset of
  15 (excluding SPCX and NBIS). Hyperliquid xyz contracts trade intraday.
  The workload meets the scale and intraday requirements. The team, deadline
  and LLM acknowledgment belong in the submission checklist. Acknowledge
  Codex assistance with the audit, implementation, experiments and documentation.
- Original processing pairs trades, filters books and validates against candles.
  It builds 10 market features, 11 wallet features, and 11 network features.
  The workshop augments the market block with three trailing realized volatilities
  and two time-of-day harmonics. The 9-name and early scripts omit networks.
  The original PoC used two purge bins. The [workshop](../../network_study/workshop_benchmark/bench.py)
  uses three, four diagnostic expanding folds and one 70/30 fit. No repeated
  out-of-sample refits occur. The holdout, peer and tree scripts also fit once.
- Existing models include persistence, HAR-linear, standardized Ridge and
  histogram gradient boosting. The peer analysis standardizes trailing 15-minute
  peer RV using training data, then fits leave-one-contract-out PC1 or an
  equal-weight control. The tree study refits PCA before chronological validation.
  The primary comparison is relative MSE, with bootstrap intervals. The old
  QLIKE values are unstable near zero and excluded from the new inference.
- The [archived results](RESULTS.md) broadly agree with the CSVs. The
  [direct return scores](../../figures/network_study/pool_pred.csv) give
  pooled R² close to zero. On the original workshop sample the pooled
  wallet contrast was −1.095% and topology versus wallets −0.057%.
  The nine-name equal-contract wallet contrast was −1.470%. With peer
  PC1 the matched wallet contrasts went from −1.049% to −0.912% (17)
  and from −1.438% to −1.018% (9). The corrected May-only June figure
  is +0.321%, with a confidence interval spanning zero. Tuned trees
  **did** beat Ridge in June (−24.742%, 95% interval −29.739 to −19.328).
  Adding wallets to trees was inconclusive. Use the archived CSVs for
  exact endpoints, especially for the real versus scrambled topology contrast.
- The old dependency list missed scikit-learn, SciPy, fsspec with an HTTP
  backend, DuckDB and websocket-client. The new requirements separate the
  workshop stack from the unrelated notebook packages. No overnight analysis,
  underlying-stock pilot or new forecasting model is included here.

## Clean run

Use Python 3.12 from the repository root. Create a virtual environment with
`python -m venv .venv` and activate it with `.venv\Scripts\Activate.ps1`
on PowerShell or `source .venv/bin/activate` on POSIX. The following commands
use the activated interpreter. With uv, use `uv venv --python 3.12` and
`uv pip install -r requirements-workshop.txt` instead.

```sh
python -m pip install -r requirements-workshop.txt
python -m pytest -q network_study/rolling
python network_study/archival_new_names/horizon_robustness/test_targets.py
python network_study/earlier_period_replication/test_early.py
python network_study/peer_factor_robustness/test_peer.py
python network_study/boosted_wallet_benchmark/test_tree.py
```

### Data and cache

[Hydromancer/hyperliquid-reservoir](https://huggingface.co/datasets/Hydromancer/hyperliquid-reservoir/tree/62c3c9408a9bcac3de26227aa2d14018480ea4d8),
CC BY 4.0 per the original data record. The public snapshot has advanced
since the workshop. This runner pins one revision. All dates below are
inclusive UTC dates for downloading and preprocessing. The projected input
stores only forecast-relevant fills and books. Candles are needed for the
original validation, not for these forecast inputs. All daily files live
in ignored `data/rolling`. Keep a single revision per cache. The downloader
uses HTTP byte ranges and skips completed files. Failed requests exit
nonzero. Rerun the same command to resume.

```sh
python network_study/rolling/download.py 2026-04-29 2026-06-30
python network_study/rolling/download.py 2026-07-01 2026-07-01 --kinds books
python network_study/rolling/download.py 2026-07-18 2026-11-17
python network_study/rolling/prepare.py 2026-04-29 2026-06-30
python network_study/rolling/prepare.py 2026-07-18 2026-11-17
```

The two October cohorts share each download. Processing pairs fills by
contract, timestamp and trade ID and checks for one buyer, seller and
taker. It reuses the original wallet aggregates and book features on a
five-minute grid, dropping invalid quotes. Five-minute price and volatility
features are assembled across UTC midnight before scoring. First run the
core Ridge commands below. Build networks once for all subsequent targets.

The [coverage audit](../../network_study/rolling/results/checks/coverage.csv)
counts 94,011,046 paired trades for the original 17, including 93,492,903
after warm-up. The three four-row IDs explain the difference from the
94,011,040 ordinary two-row IDs. The additional nine contribute 21,900,270
trades. The April 29–June 30 cache contributes 25,210,405 for the early
15. The early cache includes the recovered June 18. Forecasts still use
the matched 29 June dates.

```sh
python network_study/rolling/prepare.py 2026-04-29 2026-06-30 --network all
python network_study/rolling/prepare.py 2026-07-18 2026-11-17 --network all
```

For a short real-data check, download and prepare October 3–19 only, then run
`python network_study/rolling/run.py oct17 data/check --tags NVDA TSLA GOOGL --first 2026-10-03 --start 2026-10-12 --stop 2026-10-20 --window 7D --every 2D --peer`.
Use a new output directory each time. Do not interpret this as a full test.

### Benchmarks

Repeat this block with `oct17`, `oct9` and `june15`, changing the directory
name as well. The first command replays the historical XP and XPU Ridge
comparisons. The other commands compare static and rolling strategies with
consistent label availability. Small tables and plots can be versioned.
The predictions stay in ignored Parquet files.

```sh
python network_study/rolling/reproduce.py oct17 data/runs/oct17/legacy
python network_study/rolling/run.py oct17 data/runs/oct17/core --peer --alphas 10
python network_study/rolling/run.py oct17 data/runs/oct17/rv --peer --network
python network_study/rolling/run.py oct17 data/runs/oct17/ret --peer --network --target ret
python network_study/rolling/run.py oct17 data/runs/oct17/tree --peer --alphas 10 --models ridge hgb --tree-specs XPF XPUF --freeze-tree-grid
python network_study/rolling/run.py oct17 data/runs/oct17/expanding --modes static expanding --alphas 10 --peer
```

The fixed 200-iteration workshop HGB uses the original 17 contracts only.
After all three panels have finished, run these from the same root.
Omit `--jobs 3` for a lower-memory, single-process run.

```sh
python network_study/rolling/run.py oct17 data/runs/oct17/workshop --models ridge hgb --network --alphas 10 --workshop-hgb --jobs 3
python network_study/rolling/verify.py data/runs data/runs/checks
python network_study/rolling/overview.py data/runs data/runs/overview
```

Verification reopens the local predictions, checks the refit calendar,
purges, forecast keys and MSE, tests common-model equality across runs,
and recomputes the principal contrasts with 1-, 3- and 5-day blocks.
Its coverage check also reconciles every projected fill with the daily
trade counts. Run it after generating predictions locally. The overview
can be redrawn solely from the versioned result tables.

For the unmodified original workshop including placebo, first populate
`data/clean/hyperliquid/{fills,books,candles,features}` with the original
scripts in a **separate clean checkout**. The original extractor rewrites
existing day files. The direct commands, from the root with the environment
active, are below. Use an unused suffix. For other original experiments
see [REPRODUCE.md](REPRODUCE.md) and the actual subdirectory scripts.

```sh
python network_study/extract.py all 2
python network_study/validate.py
python network_study/features.py all
python network_study/features.py placebo 0
python network_study/workshop_benchmark/bench.py --tag replay
python network_study/workshop_benchmark/metrics.py replay
```

With Vittorio's existing local cache, add `--legacy-cache` to the new
runner to read the original features and daily books from the respective
panel directories configured in `peer_lib.PANELS`. Use that option for XP
and XPU. The rolling network path deliberately uses the new chronological
network cache even if old Z columns exist.

## Decisions frozen before the full results

- **Time.** Bins denote starts in UTC. The decision follows the close
  of [bin, bin+5 min). Quotes are stamped by their floored minute. The
  workshop targets use midpoints at E = bin+5 minutes and E+H. The return
  is their log change. RV is the square root of summed squared minute log
  changes in (E, E+H]. The price stamped E is only known after that minute
  closes. This preserves the original one-minute offset between decision
  and first label price. All H+1 minute prices must exist and the label
  matures at E+H+1 minute. No partial endpoint, backward filling or test
  target enters fitting. The original replay alone retains the published
  purge, target clipping and historical coverage conventions.
- **History.** The earliest training dates are May 1 and July 20. The common
  evaluation starts June 1 or October 12 at midnight and stops before July 1
  or November 18. The workshop 70% split instead starts October 12 at 16:45.
  Filter June 18 and intervals using its prices from scoring to match the
  missing historical day. The new archive has June 18, so past observations
  from it can inform June 19 features. July 1 books complete June labels.
- **Refits.** `--window 28D` provides four complete weeks and fits the May
  history. `--every 7D` covers each weekday per calibration with at most six
  out-of-sample fits per panel. These defaults cap tree cost without choosing
  dates from the scores. Static and expanding start at the earliest available
  history. Static fits once. Rolling retains only the preceding window.
  `--modes static rolling expanding` adds the growing-history comparison.
  Use `--start`, exclusive `--stop`, `--minutes`, and `--first` (cache start,
  including at least one warm-up day) to change dates and horizons.
- **Information.** XP is market + HAR + seasonality. XPU adds wallet activity.
  XPZ includes those wallets and the trailing 60-minute weighted counterparty
  graph. The edge-persistence statistic also uses the preceding window.
  Each UTC day includes an hour of trade history for this calculation.
  Buyer and seller IDs are assigned in time order. The old buyers-first
  encoding can reorder seller-only nodes when a later purchase appears,
  affecting the orientation-dependent assortativity statistic. Numba
  accelerates the existing per-window formulas, including their clustering
  convention. No randomized placebo is used in the new Z versus U contrast.
- **Fitting.** F denotes a leave-one-out first principal component of other
  contracts' trailing 15-minute RV. Only the selected panel enters the factor.
  The inner fit uses the first 80% of mature training history with a second
  timestamp purge before validating on the final fifth. PC1, centering,
  scaling and models are refit on the inner sample, then on the complete
  eligible training window. Fixed log1p and zero imputation have no estimated
  parameters. Only available features decide forecast eligibility. The final
  scoring mask is shared across all requested feature sets, models and modes.
- **Tuning.** The fixed Ridge control has alpha 10. The tuned grid is 1, 10,
  100, selected separately by contract and information set using validation
  MSE. The tree study reuses the four original leaf grids (7 or 15 leaves,
  minimum leaf size 50 or 150, 100 iterations, learning rate .05, seed 0).
  Here selection is per contract, not pooled over names. The freeze flag
  carries the first validation choice within each mode through later refits.
  Without it, every refit repeats selection. Omit `--tree-specs` to fit trees
  on every requested information set.
- **Uncertainty.** Each row of `contrasts.csv` reports 100 × (MSE(a)/MSE(b) − 1).
  Negative favors a. Equal-contract results average the per-contract
  percentages. Pooled results combine squared losses before taking the ratio.
  Three consecutive UTC days per circular block retain intraday dependence,
  overlap and cross-asset shocks. All competitors share 1,000 draws, seed 7.
  `pca_overlap.csv` uses paired draws for the change in wallet effect after
  conditioning on PC1. Intervals are pointwise, conditional on fitted
  forecasts, and suppressed below two blocks. These short retrospective
  panels and multiple comparisons limit inference. October cohorts share time.
  A return R² compares with the sample mean for description only.
- **Artifacts.** `scores.csv` gives per-contract and pooled MSE, MAE and R².
  `by_name.csv` gives paired effects. `calibrations.csv` records every cutoff,
  training bound, last mature timestamp, validation boundary and selection.
  `config.json` includes settings, versions, row counts, elapsed time, prediction
  size and process memory. Timing excludes earlier data preparation.

### Measured resources

The reference Windows machine had about 17 GB of installed RAM and eight
logical CPUs. Extraction used concurrent HTTP reads. Daily preparation
kept a single day's projected Arrow table and paired one contract at a time.
Allow space for the [market cache](../../network_study/rolling/results/checks/cache.json),
around 5.6 GB in decimal units, another 0.25 GB for the local prediction
tables, the Python environment and temporary files. The large cache contains
186 fill files, 187 book files, 186 daily X/U tables, 4,111 trade files
and 4,070 contract-day network files. The first day per series provides
network warm-up. No GPU was required.

The [resource table](../../network_study/rolling/results/overview/resources.csv)
records times on this machine with several jobs running concurrently.
Cached single-process forecasts took approximately 20–366 seconds per run.
Illustrative peak working sets were 621 MB for the 17-name tuned Ridge
volatility run and about 1.05 GB sampled across the fixed tree job with
three workers. The latter ran for about 390 seconds. These observations
exclude download and graph generation and are not minimum hardware specs.
