"""Matched forecasts, relative MSE and simultaneous calendar resampling."""
import numpy as np
import pandas as pd
from sklearn.metrics import r2_score


def comparisons(columns):
    for col in columns:
        mode, model, feature = col.split('_')
        base = {'XPU': 'XP', 'XPZ': 'XPU', 'XPUF': 'XPF', 'XPZF': 'XPUF',
                'XPF': 'XP'}.get(feature)
        if base:
            yield col, f'{mode}_{model}_{base}'
        if model == 'hgb':
            yield col, f'{mode}_ridge_{feature}'
        if mode != 'static':
            yield col, f'static_{model}_{feature}'


def block_counts(n, block, reps, seed):
    """Paired circular moving blocks, same calendar draws for every contract."""
    rng = np.random.default_rng(seed)
    starts = rng.integers(n, size=(reps, (n+block-1)//block))
    idx = ((starts[:, :, None]+np.arange(block)) % n).reshape(reps, -1)[:, :n]
    return np.array([np.bincount(row, minlength=n) for row in idx])


def summarize(p, block=3, reps=1000, seed=7):
    cols = list(p.columns.drop(['bin', 'tag', 'y']))
    if p.duplicated(['tag', 'bin']).any() or not np.isfinite(p[cols+['y']]).all().all():
        raise ValueError('Expected one complete matched row per contract and bin')
    scores = []
    for tag, g in list(p.groupby('tag'))+[('pooled', p)]:
        for c in cols:
            err = g[c]-g.y
            scores.append(dict(tag=tag, spec=c, n=len(g), mse=err.pow(2).mean(),
                               mae=err.abs().mean(), r2=r2_score(g.y, g[c])))
    loss = p[cols].sub(p.y, axis=0).pow(2)
    date = p.bin.dt.normalize()
    days = pd.date_range(date.min(), date.max())
    daily = loss.groupby([date, p.tag]).sum().unstack().reindex(days).fillna(0.)
    draws = block_counts(len(days), block, reps, seed)
    draws = np.vstack([np.ones(len(days)), draws])
    totals = {c: draws @ daily[c].to_numpy() for c in cols}
    contrasts, detail, estimates = [], [], {}
    for a, b in comparisons(cols):
        if b not in totals:
            continue
        x, y = totals[a], totals[b]
        with np.errstate(invalid='ignore', divide='ignore'):
            per = 100*(x/y-1)
            pooled = 100*(x.sum(axis=1)/y.sum(axis=1)-1)
        for tag, val in zip(daily[a].columns, per[0]):
            detail.append(dict(a=a, b=b, tag=tag, pct=val))
        for agg, vals in [('equal_name', per.mean(axis=1)), ('pooled', pooled)]:
            estimates[(a, b, agg)] = vals
            valid = vals[1:][np.isfinite(vals[1:])]
            lo, hi = (np.quantile(valid, [.025, .975])
                      if date.nunique() >= 2*block and len(valid) >= .95*reps
                      else (np.nan, np.nan))
            contrasts.append(dict(a=a, b=b, aggregation=agg, pct=vals[0],
                                  lo=lo, hi=hi, better=int((per[0] < 0).sum()),
                                  names=per.shape[1], days=date.nunique(), rows=len(p)))
    # Difference of paired wallet effects with/without F on the same draws.
    overlap = []
    for (a, b, agg), vals in estimates.items():
        key = (a+'F', b+'F', agg)
        if a.endswith('_XPU') and b.endswith('_XP') and key in estimates:
            diff = estimates[key]-vals
            low, high = (np.quantile(diff[1:], [.025, .975])
                         if date.nunique() >= 2*block else (np.nan, np.nan))
            overlap.append(dict(spec=a, aggregation=agg, difference_pp=diff[0], lo=low, hi=high))
    return (pd.DataFrame(scores), pd.DataFrame(contrasts), pd.DataFrame(detail),
            pd.DataFrame(overlap))


def chart(table, title, path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    t = table[table.aggregation.eq('equal_name')].copy()
    if t.empty:
        return
    labels = [a.replace('_', ' ')+'  vs  '+b.replace('_', ' ')
              for a, b in zip(t.a, t.b)]
    fig, ax = plt.subplots(figsize=(10, 2.2 + .36*len(t)))
    y = np.arange(len(t))
    ax.axvline(0, color='#64748b', lw=1)
    ax.hlines(y, t.lo, t.hi, color='#64748b', lw=1.7)
    ax.scatter(t.pct, y, c=np.where(t.pct < 0, '#00796b', '#b45309'), zorder=3)
    ax.set_yticks(y, labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_title(title, loc='left', pad=14, weight='bold')
    ax.set_xlabel('Equal-contract change in MSE (%)    ·    Negative favors the first model')
    ax.spines[['right', 'left', 'top']].set_visible(False)
    ax.grid(axis='x', color='#e2e8f0')
    ax.set_axisbelow(True)
    fig.tight_layout()
    fig.savefig(path, dpi=145, bbox_inches='tight')
    plt.close(fig)
