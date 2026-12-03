import unittest
from unittest.mock import Mock
from midas_core.webull_paper import read_position_rows


class PositionRowsTests(unittest.TestCase):
    def test_account_scoped_read(self):
        client = Mock()
        method = client.account_v2.get_account_position
        method.return_value = Mock(status_code=200, json=Mock(return_value={"data": [{"quantity": "1"}]}))
        self.assertEqual(read_position_rows(client, "paper-test"), [{"quantity": "1"}])
        method.assert_called_once_with("paper-test")
        client.order_v3.place_order.assert_not_called()

    def test_incomplete_snapshot_rejected(self):
        client = Mock()
        method = client.account_v2.get_account_position
        for payload in ({"data": [], "pagination_key": "next"}, {}, [None],
                        {"account_id": "other", "data": []}, [{"account_id": "other"}]):
            method.return_value = Mock(status_code=200, json=Mock(return_value=payload))
            with self.assertRaises(RuntimeError):
                read_position_rows(client, "paper-test")
