# 02 Mr. Jones — Market surveillance

Status: first read-only calculation implementation; no live market provider connected.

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

## Current limitation
The calculation engine accepts timestamped OHLCV JSON and optional implied volatility. The bundled example is a deterministic fixture. A live provider must be selected and validated before this stage can monitor real prices.

## Name origin
Dow Jones; association recorded in earlier design discussion.
