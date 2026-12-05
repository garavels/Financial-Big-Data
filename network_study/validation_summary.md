# Data validation summary

Coins: ['xyz:NVDA', 'xyz:TSLA', 'xyz:GOOGL', 'xyz:INTC', 'xyz:AMD', 'xyz:MU', 'xyz:AAPL', 'xyz:MSFT', 'xyz:AMZN', 'xyz:META', 'xyz:HOOD', 'xyz:SNDK', 'xyz:SKHX', 'xyz:CRCL', 'xyz:SPCX', 'xyz:NBIS', 'xyz:CRWV']

## Coverage

| source | days | first | last | rows/day (mean) |
|---|---|---|---|---|
| fills | 123 | 2026-07-18 | 2026-11-17 | 1,528,635 |
| books | 123 | 2026-07-18 | 2026-11-17 | 24,480 |
| candles | 123 | 2026-07-18 | 2026-11-17 | 21,503 |

Analysis window 2026-07-20..2026-11-17: 186,985,806 fill rows, 121 distinct days.

## Trade pairing (fills -> trades)

- fill rows per trade_id: {2: 94011040, 4: 3}
- side combinations (n_buy,n_sell): {(1, 1): 94011040, (2, 2): 3}
- price identical within pair: 100.0000%; size identical: 100.0000%
- crossed flag: {'False': 94011046, 'True': 94011046} (exactly one crossed row per trade expected)
- crossed rows per trade_id: {1: 94011040, 2: 3}
- self-trades (buyer==seller): 0.0000% of trades

## Timestamp / price sanity

- fills range: 2026-07-18 02:00:00.734000+02:00 .. 2026-11-18 00:59:59.961000+01:00
- duplicate (trade_id,address) rows: 0.0000%
- xyz:AAPL candles: 145994 rows, close range [300.25,360.68], max minute gap 28
- xyz:AMD candles: 143923 rows, close range [400.34,658.46], max minute gap 84
- xyz:AMZN candles: 145177 rows, close range [215.24,286.76], max minute gap 42
- xyz:CRCL candles: 158922 rows, close range [53.36,105.66], max minute gap 33
- xyz:CRWV candles: 124372 rows, close range [40.75,116.84], max minute gap 172
- xyz:GOOGL candles: 167007 rows, close range [272.94,383.94], max minute gap 34
- xyz:HOOD candles: 135804 rows, close range [67.35,127.68], max minute gap 38
- xyz:INTC candles: 162447 rows, close range [50.51,130.27], max minute gap 24
- xyz:META candles: 153144 rows, close range [519.03,780.97], max minute gap 37
- xyz:MSFT candles: 131621 rows, close range [377.67,566.90], max minute gap 36
- xyz:MU candles: 172641 rows, close range [649.65,1114.50], max minute gap 9
- xyz:NBIS candles: 157990 rows, close range [102.66,284.65], max minute gap 36
- xyz:NVDA candles: 168859 rows, close range [149.62,243.23], max minute gap 19
- xyz:SKHX candles: 173525 rows, close range [785.79,1437.50], max minute gap 12
- xyz:SNDK candles: 174586 rows, close range [751.50,1907.80], max minute gap 11
- xyz:SPCX candles: 171657 rows, close range [105.82,176.03], max minute gap 13
- xyz:TSLA candles: 157242 rows, close range [293.84,414.00], max minute gap 18
- xyz:AAPL: |last trade px - candle close|/close: median 0.00e+00, p99 1.71e-04 (n=145994)
- xyz:AMD: |last trade px - candle close|/close: median 0.00e+00, p99 2.31e-04 (n=143923)
- xyz:AMZN: |last trade px - candle close|/close: median 0.00e+00, p99 1.94e-04 (n=145177)
- xyz:CRCL: |last trade px - candle close|/close: median 0.00e+00, p99 2.80e-04 (n=158922)
- xyz:CRWV: |last trade px - candle close|/close: median 0.00e+00, p99 4.71e-04 (n=124372)
- xyz:GOOGL: |last trade px - candle close|/close: median 0.00e+00, p99 1.61e-04 (n=167007)
- xyz:HOOD: |last trade px - candle close|/close: median 0.00e+00, p99 3.34e-04 (n=135804)
- xyz:INTC: |last trade px - candle close|/close: median 0.00e+00, p99 2.02e-04 (n=162447)
- xyz:META: |last trade px - candle close|/close: median 0.00e+00, p99 1.72e-04 (n=153144)
- xyz:MSFT: |last trade px - candle close|/close: median 0.00e+00, p99 1.82e-04 (n=131621)
- xyz:MU: |last trade px - candle close|/close: median 0.00e+00, p99 1.77e-04 (n=172641)
- xyz:NBIS: |last trade px - candle close|/close: median 0.00e+00, p99 4.41e-04 (n=157990)
- xyz:NVDA: |last trade px - candle close|/close: median 0.00e+00, p99 1.40e-04 (n=168859)
- xyz:SKHX: |last trade px - candle close|/close: median 0.00e+00, p99 2.53e-04 (n=173525)
- xyz:SNDK: |last trade px - candle close|/close: median 0.00e+00, p99 1.93e-04 (n=174586)
- xyz:SPCX: |last trade px - candle close|/close: median 0.00e+00, p99 1.99e-04 (n=171657)
- xyz:TSLA: |last trade px - candle close|/close: median 0.00e+00, p99 1.79e-04 (n=157242)

## Activity vs US market hours

- share of fill rows during US cash hours: 36.4%
- fills/day: min 194,930, median 1,351,830, max 4,956,332
- weekend fill rows: 23,417,488 (12.5%)