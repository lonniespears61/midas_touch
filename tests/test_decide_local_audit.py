from datetime import datetime,timezone
import unittest
from research.decide_local_audit import screening


class AuditTests(unittest.TestCase):
    def row(self):
        return dict(symbol='SPY261222C00730000',quote_time=1797951600000,
            delay_minutes=0,bid='0.03',ask='0.04',bid_size='2',ask_size='3',
            instrument_id='123',contract=dict(underlying_symbol='SPY',expiration_date='2026-12-22',
                strike_price='730',option_type='CALL',multiplier='100.0000000000',
                instrument_id='123',currency='USD'))

    def test_provider_decimal_multiplier_is_integral_without_certifying_size_units(self):
        r=self.row();at=datetime.fromtimestamp(r['quote_time']/1000,timezone.utc)
        gaps,event,ask=screening(r,at)
        self.assertEqual(gaps,[])
        self.assertEqual(str(ask),'0.04')

    def test_missing_delay_and_fractional_size_are_not_eligible(self):
        r=self.row();at=datetime.fromtimestamp(r['quote_time']/1000,timezone.utc)
        r['delay_minutes']=None;r['ask_size']='1.5'
        gaps,_,_=screening(r,at)
        self.assertIn('unknown_or_nonzero_delay',gaps)
        self.assertIn('invalid_displayed_size',gaps)

    def test_invalid_and_missing_fields_do_not_produce_executable_quote(self):
        gaps,event,ask=screening({},datetime.now(timezone.utc))
        self.assertIn('invalid_or_missing_fields',gaps)
        self.assertIsNone(event)
        self.assertIsNone(ask)
