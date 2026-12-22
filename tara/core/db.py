"""One SQLite file, numbered migrations and separate read and write connections."""
import json
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

SCHEMA = Path(__file__).with_name("schema")


def pack(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class Database:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._migrate()

    def _open(self, write):
        uri = self.path.resolve().as_uri() + ("?mode=rwc" if write else "?mode=ro")
        # Autocommit mode keeps transaction control in this module only.
        db = sqlite3.connect(uri, uri=True, timeout=15, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def _migrate(self):
        with closing(self._open(True)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            for file in sorted(SCHEMA.glob("[0-9]*.sql")):
                number = int(re.match(r"\d+", file.name)[0])
                if db.execute("PRAGMA user_version").fetchone()[0] >= number:
                    continue
                # A second process may have applied it while this one waited for the lock.
                db.executescript("BEGIN IMMEDIATE;")
                try:
                    if db.execute("PRAGMA user_version").fetchone()[0] < number:
                        for statement in _statements(file.read_text(encoding="utf-8")):
                            db.execute(statement)
                        db.execute(f"PRAGMA user_version={number}")
                    db.execute("COMMIT")
                except BaseException:
                    db.execute("ROLLBACK")
                    raise

    @contextmanager
    def read(self):
        with closing(self._open(False)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            yield db

    @contextmanager
    def write(self):
        with closing(self._open(True)) as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
            except BaseException:
                db.execute("ROLLBACK")
                raise
            db.execute("COMMIT")


def _statements(script):
    """Split a script without breaking trigger bodies. executescript would commit early."""
    buffer = ""
    for line in script.splitlines(keepends=True):
        buffer += line
        if sqlite3.complete_statement(buffer):
            yield buffer
            buffer = ""
    if buffer.strip():
        raise ValueError("Unfinished statement in migration")
