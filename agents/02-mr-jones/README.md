# 02 Mr. Jones — Market surveillance

Status: first read-only calculation implementation with a Webull OpenAPI adapter; authenticated sandbox and production feed checks still pending.

## Responsibilities
Measure prices, volume, volatility, options inputs and technical movement independently. Supply factual observations to Trader Joe and respond to Joe's requests for symbols and open positions.

## Approved first indicators
- One-, three- and five-minute OHLCV candles
- Session VWAP
- Relative volume
- Short-term trend
- Rolling support and resistance
- Implied volatility when supplied by the data provider
- Twenty-period Bollinger Bands at two standard deviations
- Agreement or disagreement among the three timeframes

A Bollinger Band touch, breakout or any other indicator is an observation, never an automatic trade signal.

## Operating rules
- Read-only; no order creation, modification or cancellation.
- No buy, sell or hold recommendation.
- No prediction based only on past price movement.
- No direct Cronkite or Carnac communication.
- Trader Joe requests and combines Jones data.
- Open-position data must be available to Joe at least every five minutes.
- Missing, delayed or questionable data is reported plainly.

## Webull adapter
`webull_adapter.py` uses only Webull's official Market Data SDK client. It requests one-minute SPY bars, retains regular-session bars, converts precision-sensitive string values into Jones OHLCV input, sorts timestamps and rejects malformed or duplicate data. Jones then derives three- and five-minute candles locally.

Credentials are read only from `WEBULL_APP_KEY` and `WEBULL_APP_SECRET`; they must never be committed. The adapter contains no trading-client import and no order path. Sandbox output is explicitly labeled as possibly delayed or synthetic.

```sh
pip install webull-openapi-python-sdk
WEBULL_APP_KEY=... WEBULL_APP_SECRET=... python agents/02-mr-jones/webull_adapter.py --symbol SPY --output agents/02-mr-jones/runtime/webull_input.json
python agents/02-mr-jones/jones.py --input agents/02-mr-jones/runtime/webull_input.json
```

## Current limitation
The deterministic conversion layer is tested, but an authenticated Webull request has not yet been executed in CI. Webull's public documentation links to test-key issuance rather than publishing reusable secrets. A successful sandbox pull and a visibly delayed/synthetic Jones report remain required before this stage is merged.

## Name origin
Dow Jones; association recorded in earlier design discussion.

## BOAZ-derived evaluation candidates

Midas reuses several transparent calculations from Quinn's BOAZ project as candidate measurements: EMA 9/21/50/100/200 stacking, MACD 12/26/9 histogram and change, Bollinger direction/width/speed, VWAP position, four-indicator votes and completed larger-timeframe bars. They are labeled candidate-only and cannot create an order or become an active rule until Ben shows improvement in final true-net paper results. Midas retains its approved one-, three- and five-minute views rather than copying BOAZ's 1/5/15-minute rule.
