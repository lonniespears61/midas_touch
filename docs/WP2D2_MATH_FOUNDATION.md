# WP2D.2 · Pi mathematical foundation

November 25, 2026. Pi is a local standard-library module in `midas_core`. This delivery implements the owner's mathematical-foundation scope against main revision `a566a54`. It uses the ownership boundaries from the [Pythagoras plan](WP2D_PYTHAGORAS.md) and the conventions identified in the [inventory](WP2D1_MATH_INVENTORY.md).

## Calling Pi

Pass an identified input snapshot and explicit parameters to a measurement function. A snapshot carries the immutable source revision or set of input IDs, last observation time, earliest availability and requested cutoff. All clocks require UTC offsets. For series and endpoints the caller is responsible for constructing the snapshot from the actual constituents, including their latest receipt time. Include the forecast identity and recorded tolerance when grading. Pi reads neither a wall clock nor a data provider.

~~~python
from datetime import datetime, timezone
from midas_core import pythagoras as pi

end = datetime(2026, 3, 19, 14, 0, tzinfo=timezone.utc)
inputs = pi.Snapshot("fixture:two-endpoints:r1", end, end, end)
move = pi.endpoint_return(100, 101, "basis_points", inputs)
assert move.value == 100 and move.status == "ready"
~~~

Every measurement returns its snapshot, versioned formula identifier, units, value and readiness. Inputs available after the cutoff produce `input_not_available` and no value. Domain errors such as nonpositive endpoint prices or an impossible bar availability time raise an exception. Reuse requires identical source revisions, ordered inputs, parameters, convention and cutoff. There is no service, cache, dependency installation or AI call. [Pi implementation](../midas_core/pythagoras.py)

| Measurement | Definition and result | Consumer compatibility |
|---|---|---|
| `completed_bar` | Takes **one candidate bucket** of 1, 3 or 5 start-stamped one-minute bars. Requires an aligned start, exact count, consecutive instants and valid OHLCV. Returns first open, maximum high, minimum low, final close, summed volume, original start and UTC end. Incomplete buckets produce a missing value. Availability cannot precede the bucket end. | Jones keeps its existing session grouping, one-minute pass-through and output shape. Complete multi-minute buckets call Pi's shared OHLCV reducer. The caller supplies one instrument, source and session per bucket. |
| `ema`, `macd` | EMA uses the first full window's arithmetic mean, then weight 2/(n+1). MACD uses EMA12 − EMA26 with a 9-point SMA-seeded signal. Its ready tuple is (line, signal, histogram) in source price units. Warm-up produces no measurement. | BOAZ's existing `ema` and `macd` imports now point to Pi's series kernels, preserving aligned lists, leading `None` and the partial MACD line beginning at close 26. The complete tuple first exists at close 34. WP2B still uses its original import path. |
| `endpoint_return` | Positive finite prices; decimal simple change (end − start)/start. Require `fraction`, `percent` or `basis_points` explicitly. Result is unrounded for display purposes. | Additive API. Existing replay, Ben display and NumPy research returns keep their existing numeric types, rounding and endpoint selection. |
| `grade_direction` | Returns a Boolean for a scorable forecast. Strictly outside the percent tolerance is up/down; equality is steady. Abstentions and steady forecasts without a recorded band are ungraded. | Ben and replay retain the existing `evaluation.direction_success` import and Boolean/None contract, now backed by Pi. Existing valid forecasts retain their interpretation. |

The low-level kernels serve already validated legacy pipelines and return raw values. Consumers requiring cutoff enforcement and metadata should call the snapshot-based measurement functions. Neither API chooses a horizon, selects a trading session or assigns an execution price.

## Independent checks and compatibility

Before replacing the legacy imports, the first five foundation tests passed against the existing Jones, BOAZ and evaluation functions and the new Pi functions. Worked examples provided independent expected values:

- Three one-minute candles give open 10, high 14, low 8, close 9 and volume 13. The final minute has zero volume. A missing or repeated minute cannot complete this bucket.
- EMA3 for 1, 2, 6, 9 gives two warm-up slots, seed 3 and next value 6. Inspection of the old recurrence exposed an undefined period-zero path (division by zero); Pi rejects zero, negative and non-integer periods explicitly.
- After 33 closes at 100, a final close of 113 gives a MACD line of 2 − 26/27. The first signal is one ninth of that line; the histogram is the other eight ninths. This catches a one-bar shift or a prematurely seeded signal.
- A move from 100 to 99 is −0.01 fraction, −1 percent and −100 bp. Endpoints 99 and 101 both grade as steady within a 1 percent band around 100. Additional cases exercise just-outside values, abstention, delayed inputs and invalid clocks. [Independent tests](../tests/test_pythagoras.py)

**After migration, all 73 affected regression tests passed** in the existing environments. The counts are 38 top-level tests (including seven foundation tests), 17 Jones/BOAZ/adapter tests, 15 Ben tests and three synthetic WP2B tests. A separate smoke check from the Jones agent directory produced all three timeframes and BOAZ output on its checked-in fixture. No broker calls or historical market-data runs were needed.

To reproduce, run `python -B -m unittest discover -s DIRECTORY -p "test_*.py"` for each of `tests`, `agents/02-mr-jones`, `agents/12-ben` and `research`. Use the existing PremarketResearch Python environment for the NumPy research suite.

## Remaining decisions

- Jones historically accepts starts on nonzero seconds in some otherwise contiguous multi-minute buckets; the new completed-minute API requires exact minute alignment. Existing Jones callers retain their grouping behavior. Decide how to validate or classify such inputs before adopting the strict interface for all ingress.
- Record the real input snapshot identity and latest constituent availability upstream before exposing measurements to forecast consumers. Replay's count-of-bars horizon and WP2B's contiguous elapsed-minute horizon remain distinct. Numeric parity of endpoints alone cannot resolve missing minutes or receipt latency.
- Population versus sample Bollinger deviation, partial window conventions, probability calibration, and economics remain outside this foundation. No threshold or active rule was changed. Management review precedes broader migration or new models.
