import unittest
from midas_core.position_normalization import normalize_positions


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(account_id="paper", asset_type="option", direction="long",
                        leg_count=1, contract_id="exact-id", quantity="2", available_quantity="1")

    def test_preserves_identity_and_available_quantity(self):
        result = normalize_positions([self.row], "paper", lambda row: row)[0]
        self.assertEqual(result["contract_id"], "exact-id")
        self.assertEqual(result["quantity"], 2)
        self.assertEqual(result["available_quantity"], 1)

    def test_rejects_ambiguous_or_unsupported_positions(self):
        for change in (dict(account_id="other"), dict(leg_count=2),
                       dict(direction="short"), dict(contract_id=""),
                       dict(available_quantity="3"), dict(quantity="1.5"),
                       dict(quantity="NaN")):
            with self.assertRaises(ValueError):
                normalize_positions([{**self.row, **change}], "paper", lambda row: row)
        with self.assertRaises(ValueError):
            normalize_positions([self.row, self.row], "paper", lambda row: row)
