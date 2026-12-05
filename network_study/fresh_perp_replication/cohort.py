"""Build top-25 single-stock-perp cohort from notional ranking.

Rules (frozen in protocol.md):
- xyz venue only; underlying must be a listed single stock operating
  company (US or foreign listed). Exclude indices, ETFs/baskets,
  commodities, FX, crypto, pre-IPO/private claims.
- Rank by median daily executed notional over 30 UTC days ending
  2026-11-17 (candle volume*close proxy; verified = fills notional).
- Coverage rule: present >=25/30 days AND median >=300 1m bars/day.
- Dedup: probable same-underlying tickers collapsed (SKHY~SKHX flagged).
"""
import pandas as pd
from pathlib import Path

OUT = Path(__file__).resolve().parent / "out"
ORIG17 = {"NVDA","TSLA","GOOGL","INTC","AMD","MU","AAPL","MSFT","AMZN",
          "META","HOOD","SNDK","SKHX","CRCL","SPCX","NBIS","CRWV"}

# classification: coin -> (category, note)
# categories: stock_us, stock_foreign, index_etf, commodity_fx,
#             crypto, preipo, uncertain
CLS = {
 # ---- indices / ETFs / baskets ----
 "XYZ100":"index_etf","SP500":"index_etf","JP225":"index_etf",
 "NIFTY":"index_etf","KR200":"index_etf","SOXL":"index_etf",
 "KORU":"index_etf","EWY":"index_etf","SMH":"index_etf","TLT":"index_etf",
 "XLE":"index_etf","URNM":"index_etf","EWJ":"index_etf","EWT":"index_etf",
 "XBI":"index_etf","MAGS":"index_etf","DRAM":"index_etf",
 "SNXX":"index_etf","STRC":"index_etf","BOT":"index_etf",
 "MUU":"index_etf","PURRDAT":"crypto","JIO":"index_etf",
 "SHAZ":"index_etf","QNT":"index_etf","NCLD":"index_etf",
 "BMNR":"stock_us","LYTE":"uncertain","TWST":"uncertain",
 "BIRD":"uncertain","KSTR":"uncertain","HO":"uncertain",
 "GIGADEV":"stock_foreign","CAMBRICON":"stock_foreign",
 # ---- commodities / FX ----
 "CL":"commodity_fx","BRENTOIL":"commodity_fx","SILVER":"commodity_fx",
 "GOLD":"commodity_fx","NATGAS":"commodity_fx","COPPER":"commodity_fx",
 "PLATINUM":"commodity_fx","PALLADIUM":"commodity_fx","JPY":"commodity_fx",
 "EUR":"commodity_fx","GBP":"commodity_fx",
 # ---- pre-IPO / private claims ----
 "SPCX":"preipo","UNITREE":"preipo","ANT":"preipo","ZHIPU":"preipo",
 "CXMT":"preipo","MINIMAX":"preipo","SHEIN":"preipo","OURA":"preipo",
 "CBRS":"stock_us",   # Cerebras Systems - Nasdaq IPO 2026-05-14 (verified)
 # ---- foreign-listed single stocks ----
 "SKHX":"stock_foreign","SKHY":"uncertain",  # probable SKHX dup - verify
 "SMSN":"stock_foreign","HYUNDAI":"stock_foreign",
 "SOFTBANK":"stock_foreign","RELIANCE":"stock_foreign",
 "UMC":"stock_foreign","KIOXIA":"stock_foreign",
 # ---- US-listed single stocks (rest default) ----
}
SECTOR = {
 "SKHX":"semis","SNDK":"semis","MU":"semis","NVDA":"semis",
 "INTC":"semis","AMD":"semis","MRVL":"semis","KIOXIA":"semis",
 "AVGO":"semis","ARM":"semis","TSM":"semis","AMAT":"semis",
 "LRCX":"semis","QCOM":"semis","ASML":"semis","UMC":"semis",
 "CAMBRICON":"semis","GIGADEV":"semis","SMSN":"tech_samsung",
 "CBRS":"semis",
 "AAOI":"tech_optical","LITE":"tech_optical",
 "GOOGL":"bigtech","AAPL":"bigtech","MSFT":"bigtech","AMZN":"bigtech",
 "META":"bigtech","ORCL":"bigtech","DELL":"bigtech","IBM":"bigtech",
 "NOW":"bigtech","PLTR":"bigtech","NET":"bigtech","TWST":"bigtech",
 "TSLA":"auto_ev","RIVN":"auto_ev","HYUNDAI":"auto_ev",
 "CRCL":"crypto_adj","MSTR":"crypto_adj","COIN":"crypto_adj",
 "HOOD":"crypto_adj","BMNR":"crypto_adj",
 "MRNA":"healthcare","LLY":"healthcare","HIMS":"healthcare",
 "BB":"software_security","NFLX":"media","GME":"meme_retail",
 "DKNG":"gaming_betting","BABA":"china_adr","EBAY":"ecommerce",
 "COST":"retail","GEV":"energy_tech","IREN":"datacenter",
 "NBIS":"datacenter","CRWV":"datacenter","BE":"energy_tech",
 "BX":"financial","USAR":"defense","RDDT":"social_media",
 "ZM":"software","GLW":"components","CVX":"energy","NOK":"telecom",
 "ASML":"semis","RKLB":"space","TTWO":"gaming","LYTE":"uncertain",
 "SOFTBANK":"conglomerate","RELIANCE":"conglomerate",
 "WDC":"storage","AMZN":"bigtech",
}
STOCKS_US_DEFAULT = {"SNDK","MU","NVDA","GOOGL","INTC","TSLA","META",
 "CRCL","AMD","NBIS","AAPL","MSFT","CRWV","MSTR","MRVL","AMZN","MRNA",
 "COIN","LITE","RKLB","HOOD","BE","ORCL","PLTR","AVGO","IREN","DELL",
 "AAOI","ARM","TSM","BB","BABA","WDC","HIMS","NFLX","LLY","AMAT","NET",
 "GME","CRWD","QCOM","USAR","IBM","NOW","RDDT","RIVN","DKNG","GEV",
 "ZM","LRCX","GLW","EBAY","COST","CVX","BX","NOK","ASML","TTWO"}


def classify(coin: str):
    base = coin.split(":", 1)[-1]
    if base in CLS:
        return CLS[base]
    if base in STOCKS_US_DEFAULT:
        return "stock_us"
    return "unclassified"


def main():
    g = pd.read_csv(OUT / "notional_rank_all.csv", index_col=0)
    g.index = g.index.str.replace("xyz:", "", regex=False)
    rows = []
    for coin, r in g.iterrows():
        cat = classify(coin)
        ok_cov = (r.days >= 25) and (r.med_bars >= 300)
        eligible = cat in ("stock_us", "stock_foreign") and ok_cov
        rows.append({
            "coin": f"xyz:{coin}", "base": coin, "category": cat,
            "sector": SECTOR.get(coin, ""),
            "med_notional": r.med_not, "days": int(r.days),
            "med_bars": int(r.med_bars),
            "coverage_ok": bool(ok_cov),
            "eligible": bool(eligible),
            "in_orig17": coin in ORIG17,
            "flag": ("probable dup of SKHX - verify" if coin == "SKHY" else
                     "foreign-listed (KR/TW/JP/CN)" if cat == "stock_foreign" else ""),
        })
    df = pd.DataFrame(rows).sort_values("med_notional", ascending=False)
    df.to_csv(OUT / "cohort_classified.csv", index=False)

    elig = df[df.eligible].head(25).reset_index(drop=True)
    elig.insert(0, "rank", elig.index + 1)
    elig.to_csv(OUT / "cohort_top25.csv", index=False)
    exc = df[~df.eligible]
    exc.to_csv(OUT / "cohort_exclusions.csv", index=False)

    n_new = int((~elig.in_orig17).sum())
    print(f"eligible total: {df.eligible.sum()} | top25: {len(elig)} "
          f"| new names: {n_new} | orig17 overlap: "
          f"{int(elig.in_orig17.sum())}")
    print(elig[["rank", "coin", "med_notional", "sector", "in_orig17",
                "flag"]].to_string(index=False,
                                   float_format=lambda x: f"{x:,.0f}"))
    # sector concentration
    print("\nsector counts in top25:")
    print(elig.sector.value_counts().to_string())


if __name__ == "__main__":
    main()
