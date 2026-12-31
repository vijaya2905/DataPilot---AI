"""SQLite connections, append-only migrations and private content-addressed files."""
from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from threading import RLock
from uuid import uuid4


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def uid():
    return uuid4().hex


class StorageError(Exception):
    def __init__(self, message, status=409):
        super().__init__(message)
        self.status = status


# Add new migration strings at the end. Each version runs in a transaction.
MIGRATIONS = ["""
CREATE TABLE datasets(
 id TEXT PRIMARY KEY, name TEXT NOT NULL, extension TEXT NOT NULL, bytes INTEGER NOT NULL,
 digest TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(digest,extension,name));
CREATE TABLE dataset_versions(
 id TEXT PRIMARY KEY, dataset_id TEXT NOT NULL REFERENCES datasets ON DELETE CASCADE,
 parent TEXT REFERENCES dataset_versions ON DELETE CASCADE, number INTEGER NOT NULL,
 path TEXT NOT NULL, stats TEXT NOT NULL, created TEXT NOT NULL, UNIQUE(dataset_id,number));
CREATE INDEX version_parent ON dataset_versions(parent);
CREATE INDEX version_files ON dataset_versions(path);
CREATE TABLE activities(
 id TEXT PRIMARY KEY, version_id TEXT NOT NULL REFERENCES dataset_versions ON DELETE CASCADE,
 category TEXT NOT NULL, title TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX timeline ON activities(created DESC,id);
CREATE INDEX category_time ON activities(category,created DESC);
CREATE INDEX version_time ON activities(version_id,category,created DESC);
CREATE TABLE cleaning_operations(
 id TEXT PRIMARY KEY REFERENCES activities ON DELETE CASCADE, details TEXT NOT NULL);
CREATE TABLE analytics_results(
 id TEXT PRIMARY KEY REFERENCES activities ON DELETE CASCADE, config TEXT NOT NULL, results TEXT NOT NULL);
CREATE TABLE ml_results(
 id TEXT PRIMARY KEY REFERENCES activities ON DELETE CASCADE, config TEXT NOT NULL, results TEXT NOT NULL);
CREATE TABLE predictions(
 id TEXT PRIMARY KEY, model_id TEXT NOT NULL REFERENCES ml_results ON DELETE CASCADE,
 result TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX predictions_model ON predictions(model_id,created DESC);
CREATE TABLE conversations(
 id TEXT PRIMARY KEY REFERENCES activities ON DELETE CASCADE, started TEXT NOT NULL);
CREATE TABLE messages(
 id TEXT PRIMARY KEY, conversation_id TEXT NOT NULL REFERENCES conversations ON DELETE CASCADE,
 position INTEGER NOT NULL, role TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL,
 UNIQUE(conversation_id,position));
CREATE TABLE reports(
 id TEXT PRIMARY KEY REFERENCES activities ON DELETE CASCADE, format TEXT NOT NULL,
 config TEXT NOT NULL, path TEXT NOT NULL, bytes INTEGER NOT NULL);
CREATE INDEX report_files ON reports(path);
CREATE TABLE preferences(key TEXT PRIMARY KEY,value TEXT NOT NULL,updated TEXT NOT NULL);
"""]


class Database:
    def __init__(self, root):
        self.root = Path(root).absolute()
        self.path = self.root / "history.sqlite3"
        self.lock = RLock()
        self.ready = False

    def initialize(self):
        with self.lock:
            if self.ready:
                return
            self.check_root()
            self.root.mkdir(mode=0o700, parents=True, exist_ok=True)
            for folder in ("datasets", "reports"):
                (self.root / folder).mkdir(mode=0o700, exist_ok=True)
            self.check_root()
            db = sqlite3.connect(self.path, timeout=10)
            try:
                db.execute("PRAGMA foreign_keys=ON")
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version > len(MIGRATIONS):
                    raise StorageError("This database needs a newer version of DataPilot.")
                for n, sql in enumerate(MIGRATIONS[version:], version+1):
                    db.executescript(f"BEGIN IMMEDIATE;\n{sql}\nPRAGMA user_version={n};\nCOMMIT;")
            finally:
                db.close()
            self.ready = True

    def check_root(self):
        for path in (self.root.parent, self.root, self.path, self.root/"datasets", self.root/"reports"):
            if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
                raise StorageError("Private storage cannot use symbolic links or junctions.")

    @contextmanager
    def transaction(self, write=False):
        with self.lock:
            self.initialize()
            self.check_root()
            db = sqlite3.connect(self.path, timeout=10)
            db.row_factory = sqlite3.Row
            self.created_files = []
            self.removals = []
            staged = []
            try:
                db.execute("PRAGMA foreign_keys=ON")
                db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                yield db
                # A locked file must not destroy the record that locates it.
                for path in self.removals:
                    if path.exists():
                        if not path.is_file():
                            raise StorageError("The saved file is not a regular file.")
                        temporary = path.with_name(".removing-"+uid())
                        path.rename(temporary)
                        staged.append((path,temporary))
                db.commit()
            except Exception:
                db.rollback()
                for path,temporary in reversed(staged):
                    temporary.rename(path)
                for path in self.created_files:
                    path.unlink(missing_ok=True)
                raise
            else:
                for _,temporary in staged:
                    temporary.unlink(missing_ok=True)
            finally:
                db.close()

    def managed(self, folder, key):
        if folder not in {"datasets","reports"} or not re.fullmatch("[0-9a-f]{64}",key):
            raise StorageError("Invalid storage reference.")
        directory = self.root / folder
        path = directory / key
        if path.is_symlink() or path.resolve().parent != directory.resolve():
            raise StorageError("Unsafe storage reference.")
        return path

    def put(self, folder, content):
        key = sha256(content).hexdigest()
        path = self.managed(folder,key)
        if path.exists():
            if sha256(path.read_bytes()).hexdigest() != key:
                raise StorageError("A managed file is damaged. Its contents were left untouched.")
        else:
            with path.open("xb") as stream:
                self.created_files.append(path)
                stream.write(content)
        return key

    def read(self, folder, key):
        path = self.managed(folder,key)
        if not path.is_file():
            raise StorageError("The saved file is missing. Restore it from backup or upload the source again.",404)
        data = path.read_bytes()
        if sha256(data).hexdigest() != key:
            raise StorageError("The stored file has changed and cannot be opened.")
        return data
