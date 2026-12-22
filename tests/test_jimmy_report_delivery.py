from contextlib import closing
from datetime import datetime,timedelta,timezone
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from midas_core.jimmy_daily_report import build
from midas_core.report_delivery import send_current
from midas_core.telegram_alerts import TelegramAlerts

T=datetime(2026,12,22,1,15,tzinfo=timezone.utc)
DAY=datetime(2026,12,21).date()
CLOSE=T-timedelta(minutes=15)


class JimmyDeliveryTests(unittest.TestCase):
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.path=Path(self.folder.name)/'existing-operations.db'
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('CREATE TABLE newsboy(day TEXT,kind TEXT,body TEXT,state TEXT,stamp TEXT,PRIMARY KEY(day,kind))')
        self.sent=[]

    def sender(self, *, fail=False, recipient=456):
        def opener(request,timeout):
            self.assertEqual(timeout,10)
            self.assertTrue(request.full_url.endswith('/sendMessage'))
            self.sent.append(json.loads(request.data))
            if fail:
                raise RuntimeError('private request failure')
            return io.BytesIO(json.dumps(dict(ok=True,result=dict(message_id=9,chat=dict(id=recipient,type='private')))).encode())
        return TelegramAlerts('123:fake','456',opener=opener)

    def report(self,**kw):
        return build(DAY,now=T,**kw)

    def test_real_transport_interface_send_once_and_restart(self):
        report=self.report(expected_close=CLOSE)
        self.assertEqual(send_current(report,self.path,T,sender=self.sender()),'sent')
        self.assertEqual(send_current(report,self.path,T,sender=self.sender()),'sent')
        self.assertEqual(len(self.sent),1)
        self.assertEqual(self.sent[0],dict(chat_id='456',text=report['report']))
        with closing(sqlite3.connect(self.path)) as db:
            self.assertEqual(db.execute('SELECT kind,state FROM newsboy').fetchall(),[('jimmy-daily','sent')])

    def test_ambiguous_and_wrong_recipient_not_retried(self):
        report=self.report(expected_close=CLOSE)
        self.assertEqual(send_current(report,self.path,T,sender=self.sender(recipient=999)),'unconfirmed')
        self.assertEqual(send_current(report,self.path,T,sender=self.sender()),'unconfirmed')
        self.assertEqual(len(self.sent),1)

    def test_crash_claim_and_legacy_report_suppress_new_send(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("INSERT INTO newsboy VALUES (?,'jimmy-daily','x','sending',?)",(str(DAY),T.isoformat()))
        report=self.report(expected_close=CLOSE)
        self.assertEqual(send_current(report,self.path,T,sender=self.sender()),'sending')
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("UPDATE newsboy SET kind='session-close',state='sent'")
        self.assertEqual(send_current(report,self.path,T,sender=self.sender()),'legacy_report_present')
        self.assertEqual(self.sent,[])

    def test_preview_synthetic_and_missing_journal_not_sent(self):
        for report in (self.report(),self.report(expected_close=CLOSE,provenance='synthetic')):
            with self.assertRaises(ValueError):
                send_current(report,self.path,T,sender=self.sender())
        missing=self.path.with_name('missing.db')
        with self.assertRaises(FileNotFoundError):
            send_current(self.report(expected_close=CLOSE),missing,T,sender=self.sender())
        self.assertFalse(missing.exists())
        self.assertEqual(self.sent,[])

    def test_reject_wrong_journal_schema(self):
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('DROP TABLE newsboy')
            db.execute('CREATE TABLE newsboy(day,kind,body,state,stamp)')
        with self.assertRaises(ValueError):
            send_current(self.report(expected_close=CLOSE),self.path,T,sender=self.sender())
        self.assertEqual(self.sent,[])

    def test_critical_alert_still_independent_of_daily_report(self):
        sender=self.sender()
        self.assertTrue(sender(dict(code='blocked_reconciliation',alert_id='a'*32)))
        self.assertTrue(self.sent[0]['reply_markup']['force_reply'])
        self.assertIn('Alert ',self.sent[0]['text'])
        self.assertEqual(send_current(self.report(expected_close=CLOSE),self.path,T,sender=sender),'sent')
        self.assertNotIn('reply_markup',self.sent[1])


if __name__=='__main__':
    unittest.main()
