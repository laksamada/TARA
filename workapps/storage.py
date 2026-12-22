"""Private application stores. Diagnosis opens a read-only SQLite connection."""
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def connect(path: Path, *, write=False):
    mode = "rwc" if write else "ro"
    uri = path.resolve().as_uri() + "?mode=" + mode
    with closing(sqlite3.connect(uri, uri=True, timeout=10)) as db, db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        if not write:
            db.execute("PRAGMA query_only=ON")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
