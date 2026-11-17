# Historical replay

The replay runner accepts either Midas candle CSV files with a timestamp column or BOAZ-style files with a time_et column. Naive BOAZ times are interpreted as America/New_York.

For every Carnac prediction, Jones receives only candles timestamped at or before the input observation time. Future candles are reserved for outcomes at configured 1, 3, 5, 15, 30 and 60 minute horizons. This prevents Jones or Carnac from seeing future movement.

The first replay stage measures prediction direction and Jones candidate features. It does not fabricate option prices, fills or profit. Final true-net evaluation begins only after real option prices or a separately labeled, approved estimation model is available and Joe's paper-decision rules have been defined.

BOAZ's saved spy_1min.csv format is supported, but that data file was excluded from the supplied BOAZ archive. The supplied backtest report is not a substitute for the missing underlying candles.
