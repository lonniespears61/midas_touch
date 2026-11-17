# BOAZ logic review for Midas

Reviewed source: Lonnie's supplied BOAZ-main.zip, commit snapshot dated October 31, 2026.

## Adopt as measured Jones candidates

- Completed-bar protection: larger-timeframe values must use only finished bars.
- EMA 9/21/50/100/200 values and stack direction.
- Session VWAP position.
- MACD 12/26/9 histogram and whether momentum is strengthening.
- Bollinger 20-period, two-standard-deviation direction, width and widening/squeezing rate.
- Transparent indicator votes and cross-timeframe agreement.
- No-chase distance from VWAP as a measurable feature.

These are candidate observations. They do not become automatic trade rules until Ben shows that they improve final true-net paper results.

## Adopt as evaluation method

- Separate learning and unseen test periods.
- Record blocked/skipped opportunities as well as taken opportunities.
- Evaluate direction, movement size and final profit separately.
- Change one paper rule at a time when practical.

Midas extends this by testing news inputs, individual signals, observed combinations, actual costs and the complete agent chain.

## Do not copy as active Midas rules

- BOAZ's fixed point weights.
- Its 1/5/15-minute agreement requirement; Midas currently measures 1/3/5 minutes.
- Its 0.15% VWAP and 75-point no-chase thresholds.
- Its fixed 10–15 minute trade assumption.
- Any BOAZ live-trading, account-growth or execution policy.

Those values were designed for BOAZ and are not evidence that they improve Midas.

## Carnac conclusion

BOAZ's technical indicators belong to Jones, not Carnac. Carnac remains the news-based predictor. Carnac can benefit from BOAZ's out-of-sample evaluation discipline, but it should not receive price data or adopt BOAZ's technical voting rules. Joe later combines Carnac's prediction with Jones's independent measurements.
