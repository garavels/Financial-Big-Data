"""Read completed experiment directories and write a compact cross-panel comparison."""
import argparse
from pathlib import Path
import json

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


PANELS = {'oct17': 'Oct–Nov · original 17', 'oct9': 'Oct–Nov · additional 9',
          'june15': 'June · 15 contracts'}
EFFECTS = [
    ('rv', 'ridge_XPU', 'ridge_XP', 'Wallet activity'),
    ('rv', 'ridge_XPZ', 'ridge_XPU', 'Network beyond wallets'),
    ('rv', 'ridge_XPUF', 'ridge_XPF', 'Wallets with peer PCA'),
    ('ret', 'ridge_XPU', 'ridge_XP', 'Wallets for 5-min returns'),
    ('tree', 'hgb_XPUF', 'hgb_XPF', 'Wallets with boosted trees'),
    ('tree', 'hgb_XPF', 'ridge_XPF', 'Trees versus Ridge with PCA'),
]


def load(root):
    rows, configs = [], []
    for panel, text in PANELS.items():
        for experiment in ['core', 'rv', 'ret', 'tree', 'expanding']+(['workshop'] if panel == 'oct17' else []):
            folder = root/panel/experiment
            cfg = json.loads((folder/'config.json').read_text())
            if cfg['panel'] != panel or cfg['target'] != ('ret' if experiment == 'ret' else 'rv'):
                raise ValueError(folder)
            configs.append(dict(panel=panel, run=experiment,
                                **{c: cfg[c] for c in ['first_bin', 'last_bin', 'rows',
                                   'seconds', 'peak_or_sampled_rss_mb', 'predictions_bytes']}))
            contrasts = pd.read_csv(folder/'contrasts.csv')
            if not (contrasts.rows == cfg['rows']).all():
                raise ValueError(f'Inconsistent row counts in {folder}')
            for run, first, second, effect in EFFECTS:
                if run != experiment:
                    continue
                for mode in ['static', 'rolling']:
                    a, b = mode+'_'+first, mode+'_'+second
                    matches = contrasts[(contrasts.a == a) & (contrasts.b == b)]
                    if len(matches) != 2:
                        raise ValueError(f'Missing contrast {a}, {b} in {folder}')
                    for _, row in matches.iterrows():
                        rows.append(dict(panel=panel, cohort=text, effect=effect, mode=mode,
                                         **row.to_dict()))
    return pd.DataFrame(rows), pd.DataFrame(configs)


def figure(data, path):
    fig, axes = plt.subplots(2, 3, figsize=(14, 8.3))
    fig.subplots_adjust(left=.055, right=.973, top=.82, bottom=.135, wspace=.26, hspace=.5)
    fig.text(.055, .947, 'Equity perpetuals   /   Static and weekly refits',
             color='#142b46', weight='bold', size=20)
    fig.text(.055, .899, 'Equal-contract change in MSE (%)     •     Dots show estimates, lines show 95% paired block intervals',
             size=12, color='#374a60')
    for ax, (_, _, _, label) in zip(axes.flat, EFFECTS):
        ax.set_title(label, loc='left', pad=10, fontsize=12, weight='bold', color='#142b46')
        ax.axvline(0, color='#94a3b8', lw=1)
        for j, (key, text) in enumerate(PANELS.items()):
            ax.text(.01, (2.65-j)/3.15, text, transform=ax.transAxes,
                    size=9, color='#374a60', va='bottom',
                    bbox=dict(facecolor='white', edgecolor='none', pad=1))
            for mode, shift, color in [('static', .09, '#ac7045'), ('rolling', -.13, '#00796b')]:
                row = data[(data.effect == label) & (data.panel == key) &
                           (data['mode'] == mode)].iloc[0]
                y = 2-j+shift
                ax.hlines(y, row.lo, row.hi, color=color, lw=1.8)
                ax.scatter(row.pct, y, s=32, color=color, zorder=4, label=mode if not j else None)
        ax.set_ylim(-.42, 2.73)
        ax.set_yticks([])
        ax.locator_params(axis='x', nbins=5)
        ax.tick_params(axis='x', labelsize=9, colors='#475569')
        ax.spines[['top', 'right', 'left']].set_visible(False)
        ax.spines['bottom'].set_color('#cbd5e1')
        ax.margins(x=.1)
    handles, _ = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, ['Static', 'Weekly refit'], loc='lower left', bbox_to_anchor=(.045, .022),
               frameon=False, ncol=2, fontsize=11)
    fig.text(.41, .052, 'Negative favors the added features or trees. Each panel has its own scale.',
             size=10, color='#374a60')
    fig.savefig(path, dpi=150)
    plt.close(fig)


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('results', type=Path)
    ap.add_argument('dest', type=Path)
    args = ap.parse_args()
    data, configs = load(args.results)
    args.dest.mkdir(exist_ok=False, parents=True)
    data.to_csv(args.dest/'effects.csv', index=False)
    configs.to_csv(args.dest/'resources.csv', index=False)
    figure(data[data.aggregation == 'equal_name'], args.dest/'effects.png')
