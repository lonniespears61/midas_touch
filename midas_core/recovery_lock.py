"""Process exclusion for supported runtime and recovery operations.

The separate SQLite writer lock spans the broker call without delaying durable
journal commits. Process exit releases it. A crash never clears a claim.
"""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def exclusive_operation(database):
    path = ":memory:" if str(database) == ":memory:" else str(Path(database).resolve()) + ".guard.sqlite3"
    with closing(sqlite3.connect(path, timeout=0)) as guard:
        try:
            guard.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as exc:
            raise RuntimeError("Paper operation busy or guard unavailable") from exc
        yield
