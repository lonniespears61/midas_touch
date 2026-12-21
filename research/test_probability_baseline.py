import unittest

from research.probability_baseline import distribution, fit, observations


class ProbabilityBaselineTests(unittest.TestCase):
    def test_pattern_alignment(self):
        closes = [100, 101, 102, 101, 102, 101, 102, 101, 102, 103]
        rows = list(observations(closes, 1))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][0], (5, 3, 0))
        self.assertAlmostEqual(rows[0][1], 10000 / 102)
        self.assertEqual(list(observations(closes[:-1], 1)), [])

    def test_three_outcomes(self):
        row = distribution([10, 20, -5, 0])
        self.assertEqual(row["n"], 4)
        self.assertEqual(row["outcomes"]["up"], {"count": 2, "probability": .5, "mean_abs_bp": 15})
        self.assertEqual(row["outcomes"]["down"]["mean_abs_bp"], 5)
        self.assertEqual(row["outcomes"]["unchanged"]["probability"], .25)
        self.assertAlmostEqual(sum(x["probability"] for x in row["outcomes"].values()), 1)
        self.assertEqual(distribution([])["status"], "no_observations")
        self.assertIsNone(distribution([0])["outcomes"]["up"]["mean_abs_bp"])

    def test_no_cross_session(self):
        self.assertEqual(fit([("a", [100]*9), ("b", [110]*9)]), {})
        result = fit([("a", [100]*10), ("b", [110]*10)])[(1, (0, 0, 8))]
        self.assertEqual((result["n"], result["sessions"]), (2, 2))
        self.assertEqual(result["outcomes"]["unchanged"]["probability"], 1)

    def test_invalid_prices(self):
        with self.assertRaises(ValueError):
            list(observations([100]*9 + [float("nan")], 1))


if __name__ == "__main__":
    unittest.main()
