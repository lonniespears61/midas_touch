import unittest

from webull_adapter import (
    SANDBOX_ENDPOINT,
    _iso_utc,
    build_payload,
    normalize_history_response,
)


class WebullAdapterTests(unittest.TestCase):
    def response(self):
        return {
            "symbol": "SPY",
            "result": [
                {
                    "time": "2026-11-17T14:31:00.000+0000",
                    "open": "601.10",
                    "high": "601.40",
                    "low": "601.00",
                    "close": "601.35",
                    "volume": "12000",
                    "trading_sessions": "RTH",
                },
                {
                    "time": "2026-11-17T14:30:00.000+0000",
                    "open": "600.90",
                    "high": "601.20",
                    "low": "600.80",
                    "close": "601.10",
                    "volume": "10000",
                    "trading_sessions": "RTH",
                },
                {
                    "time": "2026-11-17T13:00:00.000+0000",
                    "open": "600.00",
                    "high": "600.10",
                    "low": "599.90",
                    "close": "600.00",
                    "volume": "500",
                    "trading_sessions": "PRE",
                },
            ],
        }

    def test_normalizes_sorts_and_filters_regular_hours(self):
        candles = normalize_history_response(self.response(), "SPY")
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[0]["open"], 600.9)
        self.assertEqual(candles[1]["volume"], 12000.0)
        self.assertLess(candles[0]["timestamp"], candles[1]["timestamp"])

    def test_list_response_selects_symbol(self):
        candles = normalize_history_response([self.response()], "spy")
        self.assertEqual(len(candles), 2)

    def test_missing_bar_field_is_rejected(self):
        response = self.response()
        del response["result"][0]["volume"]
        with self.assertRaises(ValueError):
            normalize_history_response(response, "SPY")

    def test_broker_result_envelope_preserves_symbol_selection(self):
        group = self.response()
        envelope = {"result": [{**group, "symbol": "QQQ"}, group]}
        self.assertEqual(normalize_history_response(envelope, "spy"), normalize_history_response(group, "SPY"))
        with self.assertRaises(ValueError):
            normalize_history_response(envelope, "IWM")

    def test_duplicate_timestamps_are_rejected(self):
        response = self.response()
        response["result"][1]["time"] = response["result"][0]["time"]
        with self.assertRaises(ValueError):
            normalize_history_response(response, "SPY")

    def test_unix_milliseconds_are_normalized(self):
        self.assertEqual(_iso_utc(1794925800000), "2026-11-17T14:30:00+00:00")

    def test_sandbox_payload_is_plainly_labeled(self):
        payload = build_payload("spy", [{"timestamp": "x"}], SANDBOX_ENDPOINT)
        self.assertEqual(payload["symbol"], "SPY")
        self.assertIn("sandbox", payload["source"])
        self.assertTrue(payload["warnings"])
        self.assertIsNone(payload["source_delay_seconds"])


if __name__ == "__main__":
    unittest.main()
