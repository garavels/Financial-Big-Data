"""Compiled equivalent of the per-window sparse graph statistics in features.py."""
import numpy as np
from numba import njit


@njit(cache=True)
def statistics(u, v, w, flow):
    # Input is sorted unique undirected edges on a compact node set.
    n = len(flow)
    offsets = np.zeros(n+1, np.int64)
    for i, j in zip(u, v):
        offsets[i+1] += 1
        offsets[j+1] += 1
    offsets = np.cumsum(offsets)
    cursor = offsets.copy()
    nbr = np.empty(2*len(u), np.int64)
    weight = np.empty(2*len(u))
    for i, j, value in zip(u, v, w):
        nbr[cursor[i]], nbr[cursor[j]] = j, i
        weight[cursor[i]] = weight[cursor[j]] = value
        cursor[i] += 1
        cursor[j] += 1
    strength = np.zeros(n)
    for i in range(n):
        strength[i] = weight[offsets[i]:offsets[i+1]].sum()
    weight /= weight.max()
    c = np.full(n, 1./n)
    tmp = np.empty(n)
    for _ in range(80):
        alpha = .05*c.mean()
        for i in range(n):
            value = 0.
            for k in range(offsets[i], offsets[i+1]):
                value += weight[k]*c[nbr[k]]
            tmp[i] = value+alpha
        tmp /= np.sqrt((tmp*tmp).sum())
        change = np.max(np.abs(tmp-c))
        c, tmp = tmp, c
        if change < 1.e-10:
            break
    c /= c.sum()
    assort = np.nan
    if len(u) >= 3 and strength.max() > strength.min():
        x, y = strength[u], strength[v]
        mu = (w*(x+y)).sum()/(2*w.sum())
        vx, vy = (w*(x-mu)**2).sum(), (w*(y-mu)**2).sum()
        if vx > 0 and vy > 0:
            assort = (w*(x-mu)*(y-mu)).sum()/np.sqrt(vx*vy)
    # Count ordered closed wedges and retain the workshop's factor of 1/2.
    seen = np.full(n, -1, np.int64)
    count, total = 0, 0.
    for i in range(n):
        degree = offsets[i+1]-offsets[i]
        if degree < 2:
            continue
        for k in range(offsets[i], offsets[i+1]):
            seen[nbr[k]] = i
        wedges = 0
        for k in range(offsets[i], offsets[i+1]):
            j = nbr[k]
            for t in range(offsets[j], offsets[j+1]):
                wedges += seen[nbr[t]] == i
        total += wedges/(2.*degree*(degree-1))
        count += 1
    clust = total/count if count else np.nan
    visited = np.zeros(n, np.bool_)
    stack = np.empty(n, np.int64)
    components, largest = 0, 0
    for i in range(n):
        if visited[i]:
            continue
        visited[i] = True
        components += 1
        stack[0] = i
        top, size = 1, 0
        while top:
            top -= 1
            j = stack[top]
            size += 1
            for k in range(offsets[j], offsets[j+1]):
                t = nbr[k]
                if not visited[t]:
                    visited[t] = True
                    stack[top] = t
                    top += 1
        largest = max(largest, size)
    return c.mean(), c.std(), c.max(), (c*flow).sum(), assort, clust, components, largest/n
