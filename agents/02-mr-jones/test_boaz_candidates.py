import unittest
from boaz_candidates import measure


def bars(count=240, direction=1):
    price=100.0; rows=[]
    for index in range(count):
        price += direction * 0.05
        rows.append({"close":price})
    return rows


class BoazCandidateTests(unittest.TestCase):
    def test_up_measurements_are_candidates(self):
        result=measure(bars(),105)
        self.assertEqual(result["ema_stack"],"up")
        self.assertGreater(result["macd_histogram"],-0.000001)
        self.assertTrue(result["candidate_only"])
        self.assertIn(result["candidate_direction"],{"up","mixed"})

    def test_insufficient_data_is_explicit(self):
        result=measure(bars(10),100)
        self.assertEqual(result["ema_stack"],"insufficient")
        self.assertEqual(result["candidate_direction"],"mixed")

if __name__=="__main__": unittest.main()

