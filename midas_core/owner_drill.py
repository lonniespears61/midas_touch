"""Verify a paired owner on a disposable simulation. Never accept an external journal."""
import sqlite3
import tempfile
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from secrets import token_hex

from midas_core.anomaly_suspension import AnomalySuspension
from midas_core.owner_authorization import ManualApproval
from midas_core.telegram_alerts import TelegramAlerts


class OwnerDrill(ManualApproval):
    def __init__(self, sender, *, clock=lambda: datetime.now(timezone.utc)):
        self._temp = tempfile.TemporaryDirectory(prefix="midas-demo-")
        path = Path(self._temp.name) / "demo.sqlite3"
        self._ledger = AnomalySuspension(path)
        for n in range(4):
            self._ledger.record(f"demo-{n}", clock()-timedelta(days=21))
        super().__init__(path, sender, clock=clock)

    def _command(self):
        return "TEST ONLY " + token_hex(12)

    def close(self):
        self._temp.cleanup()

    def verify(self):
        self.confirm("demo-3")
        with closing(sqlite3.connect(self.path,uri=True)) as db:
            if (db.execute("SELECT event_id FROM warren_releases").fetchall() != [("demo-3",)]
                    or db.execute("SELECT count(*) FROM warren_anomalies").fetchone() != (4,)
                    or db.execute("SELECT 1 FROM warren_resets").fetchone()
                    or db.execute("SELECT 1 FROM manual_challenge").fetchone()):
                raise RuntimeError("Unexpected simulation result")
        return True


if __name__ == "__main__":
    drill = OwnerDrill(TelegramAlerts.from_environment())
    try:
        print("Only a disposable test ledger is open. Send this private message to the paired bot.")
        print(drill.begin("demo-3"))
        input("Press Enter after sending the test message. ")
        drill.verify()
        print("Paired owner verified in simulation. No operational state changed.")
    finally:
        drill.close()
