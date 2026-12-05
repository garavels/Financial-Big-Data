"""Data validation summary for the Hyperliquid network PoC.

Checks: file coverage, trade-pairing integrity (buyer/seller matching,
double-counting), self-trades, timestamp continuity, price consistency
between fills and candles, and activity by US-market-open status.
Writes validation_summary.md and prints the same to stdout.

Uses DuckDB over the local per-day parquets so it streams ~100M+ rows
without loading everything into pandas.
"""
import sys
from pathlib import Path

import duckdb
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from config import ANALYSIS_END, ANALYSIS_START, COINS, DATA

FILL_GLOB = str(DATA / "fills" / "*.parquet")
BOOK_GLOB = str(DATA / "books" / "*.parquet")
CANDLE_GLOB = str(DATA / "candles" / "*.parquet")


def q(con, sql, **kw):
    return con.execute(sql, parameters=kw).df()


def main():
    lines = []

    def p(s=""):
        print(s)
        lines.append(s)

    p("# Data validation summary\n")
    con = duckdb.connect()
    con.execute("SET memory_limit='20GB'")
    con.execute("SET temp_directory='/tmp/duckdb_validate'")

    p(f"Coins: {COINS}\n")

    p("## Coverage\n")
    p("| source | days | first | last | rows/day (mean) |")
    p("|---|---|---|---|---|")
    covers = {}
    for name, glob, dcol in [("fills", FILL_GLOB, "date"),
                             ("books", BOOK_GLOB, "date"),
                             ("candles", CANDLE_GLOB, "date")]:
        df = q(con, f"""
            SELECT {dcol} d, COUNT(*) cnt
            FROM read_parquet('{glob}') GROUP BY {dcol} ORDER BY {dcol}""")
        covers[name] = df
        p(f"| {name} | {len(df)} | {df.d.min()} | {df.d.max()} "
          f"| {df.cnt.mean():,.0f} |")

    aw = q(con, f"""
        SELECT COUNT(*) n_rows, COUNT(DISTINCT date) d_days
        FROM read_parquet('{FILL_GLOB}')
        WHERE date >= '{ANALYSIS_START}' AND date <= '{ANALYSIS_END}'""")
    p(f"\nAnalysis window {ANALYSIS_START}..{ANALYSIS_END}: "
      f"{int(aw.n_rows.iloc[0]):,} fill rows, {int(aw.d_days.iloc[0])} "
      f"distinct days.")

    p("\n## Trade pairing (fills -> trades)\n")
    per_trade = q(con, f"""
        SELECT cnt, COUNT(*) trades FROM (
            SELECT trade_id, COUNT(*) cnt
            FROM read_parquet('{FILL_GLOB}') GROUP BY trade_id)
        GROUP BY cnt ORDER BY cnt""")
    p("- fill rows per trade_id: "
      + str({int(r.cnt): int(r.trades) for r in per_trade.itertuples()}))

    sides = q(con, f"""
        SELECT nb, ns, COUNT(*) trades FROM (
            SELECT trade_id,
                   COUNT(*) FILTER (side='buy') nb,
                   COUNT(*) FILTER (side='sell') ns
            FROM read_parquet('{FILL_GLOB}') GROUP BY trade_id)
        GROUP BY nb, ns ORDER BY trades DESC LIMIT 5""")
    p("- side combinations (n_buy,n_sell): "
      + str({(int(r.nb), int(r.ns)): int(r.trades)
             for r in sides.itertuples()}))

    chk = q(con, f"""
        SELECT AVG(CASE WHEN p_min=p_max THEN 1.0 ELSE 0.0 END) p_match,
               AVG(CASE WHEN s_min=s_max THEN 1.0 ELSE 0.0 END) s_match
        FROM (SELECT trade_id, MIN(price) p_min, MAX(price) p_max,
                     MIN(size) s_min, MAX(size) s_max
              FROM read_parquet('{FILL_GLOB}') GROUP BY trade_id)""")
    p(f"- price identical within pair: {chk.p_match.iloc[0]:.4%}; "
      f"size identical: {chk.s_match.iloc[0]:.4%}")

    cr = q(con, f"""
        SELECT crossed, COUNT(*) rows_ FROM read_parquet('{FILL_GLOB}')
        GROUP BY crossed""")
    p("- crossed flag: "
      + str({str(r.crossed): int(r.rows_) for r in cr.itertuples()})
      + " (exactly one crossed row per trade expected)")

    cpt = q(con, f"""
        SELECT cnt, COUNT(*) trades FROM (
            SELECT trade_id, COUNT(*) FILTER (crossed) cnt
            FROM read_parquet('{FILL_GLOB}') GROUP BY trade_id)
        GROUP BY cnt ORDER BY cnt""")
    p("- crossed rows per trade_id: "
      + str({int(r.cnt): int(r.trades) for r in cpt.itertuples()}))

    st = q(con, f"""
        SELECT AVG(CASE WHEN ba=sa THEN 1.0 ELSE 0.0 END) self_share
        FROM (SELECT trade_id,
                     MAX(CASE WHEN side='buy' THEN address END) ba,
                     MAX(CASE WHEN side='sell' THEN address END) sa
              FROM read_parquet('{FILL_GLOB}') GROUP BY trade_id)""")
    p(f"- self-trades (buyer==seller): {st.self_share.iloc[0]:.4%} "
      f"of trades")

    p("\n## Timestamp / price sanity\n")
    ts = q(con, f"""
        SELECT MIN(timestamp) tmin, MAX(timestamp) tmax,
               1 - COUNT(DISTINCT trade_id || '|' || address)::DOUBLE
                 / COUNT(*) dup_share
        FROM read_parquet('{FILL_GLOB}')""")
    r = ts.iloc[0]
    p(f"- fills range: {r.tmin} .. {r.tmax}")
    p(f"- duplicate (trade_id,address) rows: {r.dup_share:.4%}")

    cg = q(con, f"""
        SELECT coin, COUNT(*) n, MIN(close) cmin, MAX(close) cmax,
               MAX(gap) maxgap FROM (
            SELECT coin, close,
                   EPOCH(minute - LAG(minute) OVER
                         (PARTITION BY coin ORDER BY minute))/60.0 AS gap
            FROM read_parquet('{CANDLE_GLOB}'))
        GROUP BY coin ORDER BY coin""")
    for r in cg.itertuples():
        p(f"- {r.coin} candles: {int(r.n)} rows, "
          f"close range [{r.cmin:.2f},{r.cmax:.2f}], "
          f"max minute gap {r.maxgap:.0f}")

    px = q(con, f"""
        WITH lp AS (
            SELECT coin, date_trunc('minute', timestamp) AS m,
                   arg_max(price, timestamp) fpx
            FROM read_parquet('{FILL_GLOB}')
            GROUP BY coin, m)
        SELECT lp.coin, MEDIAN(ABS(lp.fpx - c.close)/c.close) med,
               QUANTILE_CONT(ABS(lp.fpx - c.close)/c.close, 0.99) p99,
               COUNT(*) n
        FROM lp JOIN read_parquet('{CANDLE_GLOB}') c
             ON c.coin = lp.coin AND c."minute" = lp.m
        GROUP BY lp.coin ORDER BY lp.coin""")
    for r in px.itertuples():
        p(f"- {r.coin}: |last trade px - candle close|/close: "
          f"median {r.med:.2e}, p99 {r.p99:.2e} (n={int(r.n)})")

    p("\n## Activity vs US market hours\n")
    act = q(con, f"""
        WITH et AS (
            SELECT EXTRACT(ISODOW FROM t) isodow,
                   EXTRACT(HOUR FROM t)*60 + EXTRACT(MINUTE FROM t) mins
            FROM (SELECT timezone('America/New_York', timestamp) t
                  FROM read_parquet('{FILL_GLOB}')))
        SELECT AVG(CASE WHEN isodow <= 5 AND mins >= 570 AND mins < 960
                        THEN 1.0 ELSE 0.0 END) us_share,
               AVG(CASE WHEN isodow >= 6 THEN 1.0 ELSE 0.0 END) wknd_share,
               COUNT(*) n FROM et""")
    r = act.iloc[0]
    p(f"- share of fill rows during US cash hours: {r.us_share:.1%}")
    per_day = q(con, f"""
        SELECT COUNT(*) n FROM read_parquet('{FILL_GLOB}')
        GROUP BY date""")
    p(f"- fills/day: min {int(per_day.n.min()):,}, "
      f"median {per_day.n.median():,.0f}, max {int(per_day.n.max()):,}")
    p(f"- weekend fill rows: {int(r.wknd_share * r.n):,} "
      f"({r.wknd_share:.1%})")

    out = Path(__file__).resolve().parent / "validation_summary.md"
    out.write_text("\n".join(lines))
    print(f"\nwrote {out}")


if __name__ == "__main__":
    main()
