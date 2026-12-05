"""Screen xyz universe: median daily notional over 30 UTC days ending
2026-11-17, from Hydromancer candles_1m (volume*close = quote notional,
verified vs fills). Writes out/daily_notional_30d.parquet."""
import duckdb
import pandas as pd
from datetime import date, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out"
OUT.mkdir(exist_ok=True)

d0 = date(2026, 10, 19)
days = [(d0 + timedelta(days=i)).isoformat() for i in range(30)]
base = ("https://huggingface.co/datasets/Hydromancer/"
        "hyperliquid-reservoir/resolve/main/candles_1m/"
        "candles_1m_{}.parquet")
urls = "['" + "','".join(base.format(d) for d in days) + "']"

con = duckdb.connect()
con.execute("INSTALL httpfs; LOAD httpfs;")
q = f"""SELECT coin, CAST(minute AS DATE) d,
       SUM(volume*close) notional, COUNT(*) nbars
FROM read_parquet({urls}) WHERE coin LIKE 'xyz:%'
GROUP BY 1,2"""
df = con.execute(q).df()
df.to_parquet(OUT / "daily_notional_30d.parquet", index=False)
g = df.groupby("coin").agg(med_not=("notional", "median"),
                           days=("d", "nunique"),
                           med_bars=("nbars", "median"),
                           tot_not=("notional", "sum"))
g = g.sort_values("med_not", ascending=False)
g.to_csv(OUT / "notional_rank_all.csv")
print(g.head(10).to_string(float_format=lambda x: f"{x:,.0f}"))
