"""Build X (market), U (trader), Z (network) feature matrices at 5-min bins.

Per coin xyz:NVDA / xyz:TSLA / xyz:GOOGL:

  X - returns, realized vol, volume, trade intensity, signed order-flow
      imbalance, spread, book imbalance, US-market-open control (+1 lag each
      for ret/rv).
  U - active wallets, volume concentration (HHI/top shares), trader size
      distribution, position churn, maker/taker concentration.
  Z - trailing 60-min counterparty network: eigenvector-centrality
      distribution, centrality-weighted order flow, degree assortativity,
      clustering coefficient, fragmentation, edge persistence.

Targets (computed from 1-min book mids, ffilled):
  fwd_ret_5m  - log mid-price change over the next 5 minutes
  fwd_rv_15m  - sqrt of summed squared 1-min mid log-returns over next 15 min

All features for bin t use only information up to the end of bin t.
Outputs under data/clean/hyperliquid/features/:
  features_{TAG}.parquet        - full feature matrix + targets
  trades_{TAG}.parquet          - deduplicated trade-level table (placebo)
  features_{TAG}_placebo.parquet- Z recomputed on scrambled counterparties
"""
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import (ANALYSIS_END, ANALYSIS_START, BIN_MIN, COINS, DATA,
                    NET_WINDOW_MIN)

ET = ZoneInfo("America/New_York")
BIN = pd.Timedelta(minutes=BIN_MIN)
NET_BINS = NET_WINDOW_MIN // BIN_MIN  # 12
Z_COLS = ["z_nnodes", "z_density", "z_evec_mean", "z_evec_std",
          "z_evec_top1", "z_cwof", "z_assort", "z_clust", "z_ncomp",
          "z_lccshare", "z_edgejacc"]


def load_col(source: str, col: str, coin: str) -> pd.DataFrame:
    files = sorted((DATA / source).glob("*.parquet"))
    dfs = [pd.read_parquet(f, filters=[("coin", "==", coin)])
           for f in files]
    return pd.concat(dfs, ignore_index=True)


def us_open(ts) -> np.ndarray:
    """US equity market open at timestamp (weekday 9:30-16:00 ET)."""
    s = pd.Series(ts)
    et = s.dt.tz_convert(ET)
    mins = et.dt.hour * 60 + et.dt.minute + et.dt.second / 60.0
    return ((et.dt.weekday < 5) & (mins >= 570.0) & (mins < 960.0)
            ).astype(float).values


def bin_grid(tmin: pd.Timestamp, tmax: pd.Timestamp):
    start = tmin.floor(BIN)
    end = tmax.ceil(BIN) + BIN
    return pd.date_range(start, end, freq=BIN, tz="UTC")


def build_trades(fills: pd.DataFrame, coin: str) -> pd.DataFrame:
    """One row per trade: buyer/seller addresses, notional, taker side."""
    cols = ["trade_id", "timestamp", "address", "notional", "price"]
    if "is_liquidation" in fills:
        cols.append("is_liquidation")
    buys = fills.loc[fills.side == "buy", cols].rename(
        columns={"address": "buy_addr"})
    sells = fills.loc[fills.side == "sell",
                      ["trade_id", "address"]].rename(
        columns={"address": "sell_addr"})
    tr = buys.merge(sells, on="trade_id", how="inner")
    taker = fills.loc[fills.crossed,
                      ["trade_id", "side", "address"]].rename(
        columns={"side": "taker_side", "address": "taker_addr"})
    tr = tr.merge(taker, on="trade_id", how="left")
    tr["coin"] = coin
    tr["signed_notional"] = np.where(tr.taker_side == "buy",
                                     tr.notional, -tr.notional)
    return tr.sort_values("timestamp", kind="mergesort").reset_index(drop=True)


def _bin_slices(g_sorted: np.ndarray, n: int):
    """Return (starts, ends) index arrays delimiting each bin in a sorted
    array of bin indices."""
    starts = np.searchsorted(g_sorted, np.arange(n))
    ends = np.searchsorted(g_sorted, np.arange(n) + 1)
    return starts, ends


def agg_xu(fills: pd.DataFrame, trades: pd.DataFrame, grid) -> pd.DataFrame:
    """Per-bin X and U aggregates."""
    n = len(grid) - 1
    fbin = np.clip(((fills.timestamp - grid[0]) / BIN)
                   .astype(int).values, 0, n - 1)
    tbin = np.clip(((trades.timestamp - grid[0]) / BIN)
                   .astype(int).values, 0, n - 1)

    # ---- trade-level aggregates (each trade counted once) ----
    vol = np.bincount(tbin, weights=trades.notional.values, minlength=n)
    ntr = np.bincount(tbin, minlength=n).astype(float)
    ofi_sum = np.bincount(tbin, weights=trades.signed_notional.values,
                          minlength=n)
    ofi = np.where(vol > 0, ofi_sum / np.maximum(vol, 1e-12), 0.0)

    # first/last trade price per bin (trades sorted by time -> tbin monotone)
    px_first = np.full(n, np.nan)
    px_last = np.full(n, np.nan)
    tb = trades.price.values
    nz = np.flatnonzero(ntr)
    # boundaries of each bin in the sorted trade array
    tstarts, tends = _bin_slices(tbin, n)
    for b in nz:
        s, e = tstarts[b], tends[b]
        if e > s:
            px_first[b] = tb[s]
            px_last[b] = tb[e - 1]

    # realized variance: sum of squared trade-to-trade log returns within bin
    lp = np.log(trades.price.values)
    dlp = np.diff(np.concatenate([[np.nan], lp]))
    same = np.zeros(len(trades), dtype=bool)
    same[1:] = tbin[1:] == tbin[:-1]
    r2 = np.where(same, dlp ** 2, 0.0)
    r2[~np.isfinite(r2)] = 0.0
    rv = np.bincount(tbin, weights=r2, minlength=n)

    # ---- per-(bin, wallet) aggregates over BOTH sides of fills ----
    codes, uniques = pd.factorize(fills.address.values, sort=False)
    nwal = len(uniques)
    key = fbin.astype(np.int64) * nwal + codes
    order = np.argsort(key, kind="stable")
    key_s = key[order]
    gstarts = np.flatnonzero(np.r_[True, key_s[1:] != key_s[:-1]])
    gends = np.r_[gstarts[1:], len(key_s)]
    gbin = key_s[gstarts] // nwal
    gvol = np.add.reduceat(fills.notional.values[order], gstarts)
    gsigned = np.add.reduceat(
        (np.where(fills.side.values == "buy", 1.0, -1.0)
         * fills.notional.values)[order], gstarts)
    # per-bin boundaries over groups (gbin sorted ascending)
    bstarts, bends = _bin_slices(gbin, n)

    n_wallets = np.zeros(n)
    hhi = np.zeros(n)
    top1 = np.zeros(n)
    top5 = np.zeros(n)
    wv_cv = np.full(n, np.nan)
    churn = np.zeros(n)
    for b in range(n):
        s, e = bstarts[b], bends[b]
        if e <= s:
            continue
        v = gvol[s:e]
        V = v.sum()
        if V <= 0:
            continue
        nw = e - s
        n_wallets[b] = nw
        share = v / V
        hhi[b] = np.sum(share ** 2)
        vs = np.sort(v)[::-1]
        top1[b] = vs[0] / V
        top5[b] = vs[:5].sum() / V
        if nw > 1:
            wv_cv[b] = np.sqrt(max(nw * np.sum(v * v) / V ** 2 - 1.0, 0.0))
        churn[b] = np.abs(gsigned[s:e]).sum()

    fill_vol = np.bincount(fbin, weights=fills.notional.values,
                           minlength=n)
    poschurn = np.where(fill_vol > 0,
                        churn / np.maximum(fill_vol, 1e-12), 0.0)

    # ---- maker/taker concentration (HHI within each side) ----
    is_taker = fills.crossed.values
    taker_hhi = np.zeros(n)
    maker_hhi = np.zeros(n)
    n_takers = np.zeros(n)
    notion = fills.notional.values
    for flag, out_hhi, out_cnt in [(True, taker_hhi, n_takers),
                                   (False, maker_hhi, None)]:
        sel = is_taker == flag
        if not sel.any():
            continue
        b = fbin[sel]
        c = codes[sel]
        v = notion[sel]
        key2 = b.astype(np.int64) * nwal + c
        o2 = np.argsort(key2, kind="stable")
        k2s = key2[o2]
        gs2 = np.flatnonzero(np.r_[True, k2s[1:] != k2s[:-1]])
        gb2 = k2s[gs2] // nwal
        gv2 = np.add.reduceat(v[o2], gs2)
        bs2, be2 = _bin_slices(gb2, n)
        for bb in range(n):
            s2, e2 = bs2[bb], be2[bb]
            if e2 <= s2:
                continue
            vv = gv2[s2:e2]
            V = vv.sum()
            if V <= 0:
                continue
            out_hhi[bb] = np.sum((vv / V) ** 2)
            if out_cnt is not None:
                out_cnt[bb] = e2 - s2

    # ---- trade size distribution ----
    tnot = trades.notional.values
    tsum = np.bincount(tbin, weights=tnot, minlength=n)
    tsum2 = np.bincount(tbin, weights=tnot ** 2, minlength=n)
    tmean = np.where(ntr > 0, tsum / np.maximum(ntr, 1), np.nan)
    tvar = np.where(ntr > 0, tsum2 / np.maximum(ntr, 1) - tmean ** 2,
                    np.nan)
    tcv = np.sqrt(np.maximum(tvar, 0)) / np.maximum(tmean, 1e-12)

    out = pd.DataFrame({
        "bin": grid[:-1],
        "x_rv": np.sqrt(np.maximum(rv, 0)),
        "x_vol": vol,
        "x_ntrades": ntr,
        "x_ofi": ofi,
        "us_open": us_open(grid[:-1]),
        "u_nwallets": n_wallets,
        "u_volhhi": hhi,
        "u_top1": top1,
        "u_top5": top5,
        "u_walletcv": wv_cv,
        "u_poschurn": poschurn,
        "u_takerhhi": taker_hhi,
        "u_makerhhi": maker_hhi,
        "u_ntakers": n_takers,
        "u_tradeszmean": tmean,
        "u_tradeszcv": tcv,
        "px_first": px_first,
        "px_last": px_last,
    })
    out["x_ret"] = np.nan
    out["x_rv_lag1"] = out["x_rv"].shift(1)
    return out


def book_features(books: pd.DataFrame, grid) -> pd.DataFrame:
    n = len(grid) - 1
    bidx = np.clip(((books.time - grid[0]) / BIN)
                   .astype(int).values, 0, n - 1)
    mid = (books.bid_px + books.ask_px) / 2.0
    spread = (books.ask_px - books.bid_px) / mid
    imb5 = (books.bid_sz5 - books.ask_sz5) / np.maximum(
        books.bid_sz5 + books.ask_sz5, 1e-12)
    dfb = pd.DataFrame({"b": bidx, "spread": spread.values,
                        "imb": imb5.values, "mid": mid.values})
    g = dfb.groupby("b")
    out = pd.DataFrame({
        "x_spread": g["spread"].mean().reindex(range(n)).values,
        "x_bookimb": g["imb"].mean().reindex(range(n)).values,
        "mid_last": g["mid"].last().reindex(range(n)).values,
    })
    out["bin"] = grid[:-1]
    return out


def mid_price_series(books: pd.DataFrame) -> pd.Series:
    books = books.copy()
    books["mid"] = (books.bid_px + books.ask_px) / 2.0
    books["minute"] = books.time.dt.floor("min")
    s = books.groupby("minute")["mid"].last().sort_index()
    full = pd.date_range(s.index.min(), s.index.max(), freq="min",
                         tz="UTC")
    return s.reindex(full).ffill()


def rv_bins(mid1m: pd.Series, grid) -> np.ndarray:
    """Per-bin realized vol = sqrt of summed squared 1-min mid log-returns
    inside each 5-min bin. Same construction as the fwd_rv_15m target."""
    n = len(grid) - 1
    r1 = np.log(mid1m.values[1:] / mid1m.values[:-1])
    r1_ns = mid1m.index.values[1:].astype("datetime64[ns]").astype(np.int64)
    idx_ns = mid1m.index.values.astype("datetime64[ns]").astype(np.int64)
    start_ns = grid[:-1].values.astype("datetime64[ns]").astype(np.int64)
    end_ns = grid[1:].values.astype("datetime64[ns]").astype(np.int64)
    cum = np.concatenate([[0.0], np.cumsum(r1 ** 2)])
    j0 = np.searchsorted(r1_ns, start_ns, side="left")
    j1 = np.searchsorted(r1_ns, end_ns, side="left")
    j1 = np.minimum(j1, len(r1))
    return np.sqrt(np.maximum(cum[j1] - cum[j0], 0.0))


def targets(mid1m: pd.Series, grid) -> pd.DataFrame:
    n = len(grid) - 1
    ends = grid[1:]
    end_ns = ends.values.astype("datetime64[ns]").astype(np.int64)
    idx_ns = mid1m.index.values.astype("datetime64[ns]").astype(np.int64)
    pos = np.clip(np.searchsorted(idx_ns, end_ns, side="right") - 1,
                  0, len(mid1m) - 1)
    p_end = mid1m.values[pos]
    fwd_ret = np.full(n, np.nan)
    fwd_ret[:-1] = np.log(p_end[1:] / p_end[:-1])
    r1 = np.log(mid1m.values[1:] / mid1m.values[:-1])
    r1_ns = idx_ns[1:]
    cum = np.concatenate([[0.0], np.cumsum(r1 ** 2)])
    j0 = np.searchsorted(r1_ns, end_ns, side="right")
    j1 = np.searchsorted(r1_ns, end_ns + 15 * 60 * 1_000_000_000,
                         side="right")
    j1 = np.minimum(j1, len(r1))
    rv = cum[j1] - cum[j0]
    return pd.DataFrame({"bin": grid[:-1], "fwd_ret_5m": fwd_ret,
                         "fwd_rv_15m": np.sqrt(np.maximum(rv, 0))})


def network_features(trades: pd.DataFrame, grid, placebo: bool = False,
                     seed: int = 0, *, chronological_codes: bool = False,
                     graph_stats=None):
    """Z features: trailing 60-min counterparty network stats per bin."""
    n = len(grid) - 1
    rng = np.random.default_rng(seed)

    if chronological_codes:
        # Never let a later first purchase reorder past seller-only nodes.
        both = trades[["buy_addr", "sell_addr"]].to_numpy().ravel()
        all_codes, _ = pd.factorize(both, sort=False)
        buy_c, sell_c = all_codes[::2], all_codes[1::2]
    else:
        both = pd.concat([trades.buy_addr, trades.sell_addr], ignore_index=True)
        all_codes, _ = pd.factorize(both, sort=False)
        buy_c = all_codes[:len(trades)]
        sell_c = all_codes[len(trades):]
    n_codes = int(all_codes.max()) + 1 if len(all_codes) else 0
    notion = trades.notional.values
    ts_i8 = trades.timestamp.values.astype("datetime64[ns]").astype(np.int64)
    bin_ns = BIN.value
    grid0_ns = grid[0].value
    trade_bin = np.clip((ts_i8 - grid0_ns) // bin_ns, 0, n - 1)

    out = {k: np.full(n, np.nan) for k in Z_COLS}
    prev_edges = None
    t0 = time.time()

    for b in range(n):
        lo_bin = max(0, b - NET_BINS + 1)
        i0 = np.searchsorted(trade_bin, lo_bin)
        i1 = np.searchsorted(trade_bin, b + 1)
        if i1 <= i0:
            prev_edges = None
            continue
        bc = buy_c[i0:i1]
        sc = sell_c[i0:i1]
        nt = notion[i0:i1]
        allb, alls, alln = bc, sc, nt
        if placebo:
            sc = sc[rng.permutation(len(sc))]

        # node signed flow over ALL window trades (incl. self-trades)
        fsum = (np.bincount(allb, weights=alln, minlength=n_codes)
                - np.bincount(alls, weights=alln, minlength=n_codes))
        nodeset = np.unique(np.concatenate([allb, alls]))
        nnodes = len(nodeset)
        out["z_nnodes"][b] = nnodes
        Vwin = alln.sum()

        keep = bc != sc
        bc2, sc2, nt2 = bc[keep], sc[keep], nt[keep]
        eset = set()
        E = 0
        eu = ev = w = None
        nn = 0
        if len(bc2):
            # edge keys in GLOBAL node-code space so they are comparable
            # across windows (for edge persistence)
            gu = np.minimum(bc2, sc2)
            gv = np.maximum(bc2, sc2)
            eset = set((gu * n_codes + gv).tolist())
            nodes = np.unique(np.concatenate([bc2, sc2]))
            nn = len(nodes)
            u = np.searchsorted(nodes, bc2)
            v = np.searchsorted(nodes, sc2)
            key = np.minimum(u, v) * nn + np.maximum(u, v)
            uk, inv = np.unique(key, return_inverse=True)
            w = np.bincount(inv, weights=nt2)
            eu = uk // nn
            ev = uk % nn
            E = len(uk)
        if nnodes > 1:
            out["z_density"][b] = 2 * E / (nnodes * (nnodes - 1))

        if E >= 1 and graph_stats is not None:
            stats = graph_stats(eu, ev, w, fsum[nodes] / max(Vwin, 1e-12))
            for key, value in zip(Z_COLS[2:-1], stats, strict=True):
                out[key][b] = value
        elif E >= 1:
            # weighted adjacency (compact node indexing)
            W = sp.coo_matrix((np.r_[w, w],
                               (np.r_[eu, ev], np.r_[ev, eu])),
                              shape=(nn, nn)).tocsr()
            W.sum_duplicates()
            s = np.asarray(W.sum(axis=1)).ravel()

            # eigenvector centrality: power iteration + teleportation
            wmax = W.data.max() if W.data.size else 1.0
            Wn = W / wmax
            alpha = 0.05
            c = np.full(nn, 1.0 / nn)
            for _ in range(80):
                cn = Wn @ c + alpha * c.mean()
                nrm = np.linalg.norm(cn)
                if nrm == 0:
                    break
                cn /= nrm
                if np.max(np.abs(cn - c)) < 1e-10:
                    c = cn
                    break
                c = cn
            c = c / c.sum()
            out["z_evec_mean"][b] = c.mean()
            out["z_evec_std"][b] = c.std()
            out["z_evec_top1"][b] = c.max()

            # centrality-weighted order flow
            f_node = fsum[nodes] / max(Vwin, 1e-12)
            out["z_cwof"][b] = float(np.sum(c * f_node))

            # weighted degree assortativity
            if E >= 3 and s.max() > s.min():
                x, y = s[eu], s[ev]
                wmean = np.sum(w * (x + y)) / (2 * w.sum())
                cov = np.sum(w * (x - wmean) * (y - wmean))
                vx = np.sum(w * (x - wmean) ** 2)
                vy = np.sum(w * (y - wmean) ** 2)
                if vx > 0 and vy > 0:
                    out["z_assort"][b] = cov / np.sqrt(vx * vy)

            # clustering coefficient (unweighted projection)
            A = W.copy()
            A.data[:] = 1.0
            deg = np.asarray(A.sum(axis=1)).ravel()
            if nn > 2:
                A2 = (A @ A).tocsr()
                M = A2.multiply(A).tocsr()
                tri = np.asarray(M.sum(axis=1)).ravel() / 2.0
                dnm = deg * (deg - 1)
                ok = dnm > 0
                if ok.any():
                    cc = tri[ok] / dnm[ok]
                    out["z_clust"][b] = cc.mean()

            # fragmentation
            ncomp, labels = sp.csgraph.connected_components(
                A, directed=False, return_labels=True)
            sizes = np.bincount(labels)
            out["z_ncomp"][b] = ncomp
            out["z_lccshare"][b] = sizes.max() / nn

        # edge persistence vs previous non-empty window
        if prev_edges is not None:
            inter = len(eset & prev_edges)
            union = len(eset | prev_edges)
            out["z_edgejacc"][b] = inter / union if union else 1.0
        prev_edges = eset if E else set()
        if b % 1000 == 0:
            print(f"  net bin {b}/{n} {time.time()-t0:.0f}s", flush=True)
    return pd.DataFrame(out)


def run_coin(coin: str, placebo: bool = False, seed: int = 0):
    tag = coin.split(":", 1)[1]
    feat_dir = DATA / "features"
    feat_dir.mkdir(parents=True, exist_ok=True)
    suffix = "_placebo" if placebo else ""

    if placebo:
        base = pd.read_parquet(feat_dir / f"features_{tag}.parquet")
        trades = pd.read_parquet(feat_dir / f"trades_{tag}.parquet")
        grid = pd.date_range(base.bin.min(),
                             base.bin.max() + BIN, freq=BIN, tz="UTC")
        z = network_features(trades, grid, placebo=True, seed=seed)
        for c in Z_COLS:
            base[c] = z[c].values
        out = feat_dir / f"features_{tag}_placebo.parquet"
        base.to_parquet(out, index=False)
        print(f"placebo wrote {out}", flush=True)
        return base

    print(f"=== {coin} ===", flush=True)
    t0 = time.time()
    fills = load_col("fills", "x", coin).sort_values(
        "timestamp", kind="mergesort").reset_index(drop=True)
    books = load_col("books", "x", coin).sort_values(
        "time", kind="mergesort").reset_index(drop=True)
    print(f"  loads: fills {len(fills)}, books {len(books)} "
          f"({time.time()-t0:.0f}s)", flush=True)

    ts_all = pd.concat([fills.timestamp, books.time])
    grid = bin_grid(ts_all.min(), ts_all.max())
    trades = build_trades(fills, coin)
    trades.to_parquet(feat_dir / f"trades_{tag}.parquet", index=False)

    xu = agg_xu(fills, trades, grid)
    bf = book_features(books, grid)
    df = xu.merge(bf, on="bin", how="left")
    mid_last = df["mid_last"].ffill()
    df["x_ret"] = np.log(mid_last / mid_last.shift(1))
    df.loc[df.x_ret.abs() > 0.5, "x_ret"] = np.nan
    df["x_ret"] = df["x_ret"].fillna(0.0)
    df["x_ret_lag1"] = df["x_ret"].shift(1).fillna(0.0)
    df = df.drop(columns=["mid_last"])

    mid1m = mid_price_series(books)
    # contemporaneous RV from the same 1-min mid series as the targets
    df["x_rv"] = rv_bins(mid1m, grid)
    df["x_rv_lag1"] = df["x_rv"].shift(1)
    tgt = targets(mid1m, grid)
    df = df.merge(tgt, on="bin", how="left")

    print(f"  XU done ({time.time()-t0:.0f}s); network...", flush=True)
    z = network_features(trades, grid, placebo=False, seed=seed)
    df = pd.concat([df.reset_index(drop=True),
                    z.reset_index(drop=True)], axis=1)
    df["coin"] = coin
    df["date"] = df["bin"].dt.date.astype(str)

    out = feat_dir / f"features_{tag}.parquet"
    df.to_parquet(out, index=False)
    print(f"  wrote {out} ({time.time()-t0:.0f}s)", flush=True)
    return df


def shard_coins(idx: int, nshards: int):
    return COINS[idx::nshards]


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else "all"
    if which == "placebo":
        seed = int(sys.argv[2]) if len(sys.argv) > 2 else 0
        idx = int(sys.argv[3]) if len(sys.argv) > 3 else 0
        nsh = int(sys.argv[4]) if len(sys.argv) > 4 else 1
        for c in shard_coins(idx, nsh):
            run_coin(c, placebo=True, seed=seed)
    elif which == "shard":
        idx = int(sys.argv[2])
        nsh = int(sys.argv[3])
        for c in shard_coins(idx, nsh):
            run_coin(c)
    elif which == "all":
        for c in COINS:
            run_coin(c)
    else:
        for c in COINS:
            if which.lower() in c.lower():
                run_coin(c)
