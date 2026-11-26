import unittest
from datetime import datetime, timedelta, timezone

from wp2d3_movement import future_label
from midas_core.movement import Outlook, historical_scales, movement_step
from midas_core.pythagoras import Snapshot


class MovementTests(unittest.TestCase):
    def path(self, closes, slots=None):
        states = []
        for i,c in zip(slots or range(len(closes)), closes):
            end = datetime(2026,3,19,14,tzinfo=timezone.utc)+timedelta(minutes=5*i)
            snap = Snapshot(str(i),end,end,end)
            states.append(movement_step(states[-1] if states else None,100,c,10,snap).value)
        return states

    def test_confirm_recover_reverse(self):
        prices = [100.05,100.20,101,100.85,101,100.79]
        states = self.path(prices)
        self.assertEqual([s.phase for s in states],
                         ["ordinary","trend","trend","pullback","trend","reversal"])
        self.assertEqual(states[-1].direction,-1)
        self.assertEqual(states[3].age_minutes,10)
        self.assertEqual(self.path(prices[:4]),states[:4])
        self.assertEqual(future_label(states,2),(1,15))
        self.assertIsNone(future_label(states,4))

    def test_downtrend_and_gap(self):
        states = self.path([99,98,98.15,98.25])
        self.assertEqual([s.phase for s in states],["trend","trend","pullback","reversal"])
        self.assertEqual(future_label(states,0),(1,15))
        self.assertIsNone(future_label([states[0],None,*states[2:]],0))
        self.assertEqual(self.path([99,100.01],[0,2])[-1].phase,"ordinary")

    def test_unavailable_input_and_scale(self):
        end = datetime.now(timezone.utc)
        snap = Snapshot("a",end,end+timedelta(seconds=1),end)
        self.assertIsNone(movement_step(None,100,101,10,snap).value)
        snap = Snapshot("b",end,end,end)
        self.assertEqual(movement_step(None,100,101,None,snap).status,"missing_scale")

    def test_reference_scales_and_conditional_estimate(self):
        days = [[2]*6+[4]*72 for _ in range(20)]
        self.assertEqual(historical_scales(days),([2]+[4]*12,4))
        days[0][0] = None
        self.assertEqual(historical_scales(days),([None]+[4]*12,None))
        self.assertEqual(Outlook.fit([(1,0,15),(0,1,5)]),Outlook(.5,.5,10))
