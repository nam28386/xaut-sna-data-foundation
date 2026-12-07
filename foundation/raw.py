"""Immutable, checksummed JSONL chunks with a SQLite manifest."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from fcntl import flock, LOCK_EX
from base64 import b64decode, b64encode
import gzip
from io import BytesIO
from hashlib import sha256, file_digest
import json
import os
from pathlib import Path
import sqlite3
from tempfile import NamedTemporaryFile
from time import time_ns


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def digest(payload):
    return sha256(payload).hexdigest()


def git_boundary(path):
    git = path / ".git"
    return git.is_file() or (git / "HEAD").is_file()


class QuotaExceeded(ValueError):
    """A cooperative storage write reservation exceeds the shared budget."""


def checked_file(path, checksum):
    with path.open("rb") as source:
        if file_digest(source, "sha256").hexdigest() != checksum:
            raise ValueError(f"File checksum mismatch: {path.name}")


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def publish_file(path, payload):
    """Write a bounded, fsynced staging file and publish by hard link."""
    if path.exists():
        checked_file(path, digest(payload))
        return
    with NamedTemporaryFile(dir=path.parent, prefix=".staging-", delete=False) as staging:
        temporary = Path(staging.name)
        try:
            for offset in range(0, len(payload), 65536):
                staging.write(memoryview(payload)[offset:offset + 65536])
            staging.flush()
            os.fsync(staging.fileno())
            os.link(temporary, path)
            sync_directory(path.parent)
        finally:
            temporary.unlink()


@dataclass(frozen=True)
class Record:
    run_id: str
    source_id: str
    connection_id: str
    channel: str
    instrument_key: str | None
    ingest_seq: int
    local_receive_ts_ns: int
    payload: bytes
    source_timestamps: dict
    provenance: dict
    receive_clock_source: str = "system_utc"

    def as_envelope(self):
        if not all((self.run_id, self.source_id, self.connection_id, self.channel, self.receive_clock_source)):
            raise ValueError("Missing raw envelope identity")
        if type(self.ingest_seq) is not int or self.ingest_seq < 0:
            raise ValueError("Invalid ingest sequence")
        if type(self.local_receive_ts_ns) is not int or self.local_receive_ts_ns <= 0:
            raise ValueError("Invalid local receive timestamp")
        return {
            "schema_version": 1,
            "run_id": self.run_id,
            "source_id": self.source_id,
            "connection_id": self.connection_id,
            "channel": self.channel,
            "instrument_key": self.instrument_key,
            "ingest_seq": self.ingest_seq,
            "local_receive_ts_ns": self.local_receive_ts_ns,
            "receive_clock_source": self.receive_clock_source,
            "payload_base64": b64encode(self.payload).decode("ascii"),
            "payload_sha256": digest(self.payload),
            "source_timestamps": self.source_timestamps,
            "provenance": self.provenance,
        }


def payload_of(envelope):
    payload = b64decode(envelope["payload_base64"], validate=True)
    if digest(payload) != envelope["payload_sha256"]:
        raise ValueError("Raw payload checksum mismatch")
    return payload


class RawStore:
    def __init__(self, root, *, namespace, quota_bytes, chunk_bytes, permission_status, retention_policy, quota_root=None):
        if namespace not in {"synthetic", "real"} or not permission_status or not retention_policy:
            raise ValueError("Storage namespace, permission and retention are required")
        if namespace == "real" and permission_status != "authorized":
            raise ValueError("Real data requires explicit storage authorization")
        if not 0 < chunk_bytes <= quota_bytes:
            raise ValueError("Invalid storage limits")
        base = Path(root).resolve()
        parents_with_store = [parent for parent in base.parents if (parent / ".xaut-quota.lock").is_file()
                              or (parent / namespace / "manifest.sqlite3").is_file()]
        self.quota_root = Path(quota_root).resolve() if quota_root else (
            parents_with_store[-1] if parents_with_store else base)
        if not base.is_relative_to(self.quota_root):
            raise ValueError("Namespace must belong to its shared quota root")
        storage = base / namespace
        self.root = storage / "raw"
        self.database = storage / "manifest.sqlite3"
        if namespace == "real":
            for path in (storage, self.root, self.database):
                resolved = path.resolve()
                if resolved != path or any(git_boundary(parent) for parent in (resolved, *resolved.parents)):
                    raise ValueError("Real data storage must be outside a Git checkout")
        self.root.mkdir(parents=True, exist_ok=True)
        self.chunk_bytes = chunk_bytes
        self.quota_bytes = quota_bytes
        self.permission = permission_status
        self.retention = retention_policy
        # Tiny budgets can still reject an oversized first record without creating SQLite.
        if self.database.exists() or self.quota_bytes >= 65536:
            with self.writer(), self.connect() as db:
                self.prepare_database(db)
            self.recovery = self.reconcile()
        else:
            self.recovery = []

    @contextmanager
    def writer(self):
        with (self.quota_root / ".xaut-quota.lock").open("ab") as lock:
            flock(lock, LOCK_EX)
            yield

    def prepare_database(self, db):
        with self.transaction(db, 0):
            db.execute("""CREATE TABLE IF NOT EXISTS chunks (
                id INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, path TEXT NOT NULL,
                bytes INTEGER NOT NULL, records INTEGER NOT NULL, run_id TEXT NOT NULL,
                source_id TEXT NOT NULL, connection_id TEXT NOT NULL,
                seq_first INTEGER NOT NULL, seq_last INTEGER NOT NULL,
                receive_first_ns INTEGER NOT NULL, receive_last_ns INTEGER NOT NULL,
                code_revision TEXT NOT NULL, permission_status TEXT NOT NULL,
                retention_policy TEXT NOT NULL, created_ns INTEGER NOT NULL
            )""")
            db.execute("""CREATE INDEX IF NOT EXISTS chunk_stream
                          ON chunks (run_id, source_id, connection_id, seq_last)""")
            db.execute("""CREATE TABLE IF NOT EXISTS quarantine (
                artifact TEXT NOT NULL, reason TEXT NOT NULL, manifest_row TEXT,
                PRIMARY KEY (artifact, reason)
            )""")

    @contextmanager
    def transaction(self, db, extra_bytes):
        # DELETE journal, no attached DBs or savepoints. Reserve the existing DB
        # pages plus rollback record overhead and cap growth for this transaction.
        if db.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
            raise ValueError("Quota-managed manifest requires DELETE journal mode")
        db.execute("PRAGMA cache_spill=OFF")
        db.execute("PRAGMA synchronous=FULL")
        page_size = db.execute("PRAGMA page_size").fetchone()[0]
        pages = db.execute("PRAGMA page_count").fetchone()[0]
        growth = 8
        self.check_capacity(extra_bytes, reserve_bytes=pages * (page_size + 8) + growth * page_size + 4096)
        db.execute(f"PRAGMA max_page_count={pages + growth}")
        db.execute("BEGIN IMMEDIATE")
        try:
            with db:
                yield
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_FULL:
                raise QuotaExceeded("SQLite manifest exhausted its reserved growth") from exc
            raise

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=5)) as db, db:
            yield db

    def check_capacity(self, extra_bytes, *, reserve_bytes=0):
        seen = set()
        used = 0
        directories = [self.quota_root]
        while directories:
            with os.scandir(directories.pop()) as entries:
                for entry in entries:
                    if entry.is_symlink():
                        raise ValueError("Storage contains a symbolic link")
                    if entry.is_dir(follow_symlinks=False):
                        directories.append(entry.path)
                    elif entry.is_file(follow_symlinks=False):
                        stat = entry.stat(follow_symlinks=False)
                        identity = (stat.st_dev, stat.st_ino)
                        if identity not in seen:
                            used += stat.st_size
                            seen.add(identity)
        if used + extra_bytes + reserve_bytes > self.quota_bytes:
            raise QuotaExceeded("Unified storage quota exceeded")

    def publish_normalized(self, path, payload):
        expected = self.root.parent / "normalized"
        target = Path(path).absolute()
        if not target.is_relative_to(expected) or target.resolve() != target:
            raise ValueError("Normalized output must remain in its storage namespace")
        with self.writer():
            if target.exists():
                checked_file(target, digest(payload))
                return
            self.check_capacity(len(payload))
            publish_file(target, payload)

    def quarantine_file(self, path, reason):
        directory = self.root.parent / "quarantine" / reason / path.relative_to(self.root.parent).parent
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / path.name
        if target.exists():
            with path.open("rb") as source:
                checksum = file_digest(source, "sha256").hexdigest()
            target = directory / f"{path.name}.{checksum}"
        if target.exists():
            # Identical entries from repeated interrupted retries share content.
            checked_file(target, checksum)
            path.unlink()
        else:
            os.replace(path, target)
        sync_directory(directory)
        sync_directory(path.parent)

    def reconcile(self):
        """Preserve uncommitted evidence and retire bad catalog rows on restart."""
        result = []
        with self.writer(), self.connect() as db:
            indexed = {}
            for row in db.execute("SELECT * FROM chunks"):
                indexed[row[2]] = row
            for path in sorted(self.root.iterdir()):
                if path.name.startswith(".staging-") or (
                    path.name.endswith(".jsonl.gz") and path.name not in indexed
                ):
                    reason = "interrupted_staging" if path.name.startswith(".staging-") else "uncommitted_raw"
                    self.quarantine_file(path, reason)
                    result.append((path.name, reason))
            for path in sorted((self.root.parent / "normalized").rglob(".staging-*")):
                self.quarantine_file(path, "interrupted_staging")
                result.append((path.name, "interrupted_staging"))
            invalid = []
            for filename, row in sorted(indexed.items()):
                path = self.root / filename
                reason = None
                if filename != f"{row[1]}.jsonl.gz":
                    reason = "invalid_manifest_path"
                elif not path.is_file() or path.is_symlink():
                    reason = "missing_raw"
                else:
                    try:
                        checked_file(path, row[1])
                    except ValueError:
                        reason = "checksum_mismatch"
                if reason:
                    invalid.append((filename, reason, row))
            if invalid:
                for filename, reason, row in invalid:
                    with self.transaction(db, 0):
                        db.execute("INSERT OR IGNORE INTO quarantine VALUES (?, ?, ?)",
                                   (filename, reason, canonical_json(row).decode()))
                        db.execute("DELETE FROM chunks WHERE id = ?", (row[0],))
                    if reason == "checksum_mismatch":
                        self.quarantine_file(self.root / filename, reason)
                    result.append((filename, reason))
        return result

    def append(self, records, *, code_revision):
        if not code_revision:
            raise ValueError("Code revision is required")
        lines = bytearray()
        count = 0
        last = None
        for record in records:
            envelope = record.as_envelope()
            stream = (record.run_id, record.source_id, record.connection_id)
            if last is None:
                first = record
                first_stream = stream
            elif stream != first_stream or record.ingest_seq <= last.ingest_seq:
                raise ValueError("Chunk must preserve the order of exactly one connection")
            line = canonical_json(envelope) + b"\n"
            if len(lines) + len(line) > self.chunk_bytes:
                raise ValueError("Uncompressed chunk limit exceeded")
            lines.extend(line)
            count += 1
            last = record
        if last is None:
            raise ValueError("Empty raw chunk")
        compressed = gzip.compress(lines, mtime=0)
        checksum = digest(compressed)
        path = self.root / f"{checksum}.jsonl.gz"
        with self.writer():
            if not self.database.exists():
                self.check_capacity(65536 + len(compressed))
            with self.connect() as db:
                if not db.execute("SELECT 1 FROM sqlite_master WHERE name='chunks'").fetchone():
                    self.prepare_database(db)
                if db.execute("SELECT 1 FROM chunks WHERE sha256 = ?", (checksum,)).fetchone():
                    checked_file(path, checksum)
                    return checksum
                previous = db.execute(
                    """SELECT MAX(seq_last) FROM chunks
                       WHERE run_id = ? AND source_id = ? AND connection_id = ?""", first_stream
                ).fetchone()[0]
                if previous is not None and first.ingest_seq <= previous:
                    raise ValueError("Raw chunk overlaps committed ingest sequences")
                with self.transaction(db, 0 if path.exists() else len(compressed)):
                    publish_file(path, compressed)
                    db.execute(
                        """INSERT INTO chunks (
                            sha256, path, bytes, records, run_id, source_id, connection_id,
                            seq_first, seq_last, receive_first_ns, receive_last_ns,
                            code_revision, permission_status, retention_policy, created_ns
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (checksum, path.name, len(compressed), count, *first_stream, first.ingest_seq,
                         last.ingest_seq, first.local_receive_ts_ns, last.local_receive_ts_ns,
                         code_revision, self.permission, self.retention, time_ns()),
                    )
        return checksum

    def iter_stream(self, run_id, source_id, connection_id):
        if not self.database.exists():
            return
        with self.connect() as db:
            chunks = db.execute(
                """SELECT sha256, path, records, seq_first, seq_last FROM chunks WHERE run_id = ?
                   AND source_id = ? AND connection_id = ? ORDER BY seq_first""",
                (run_id, source_id, connection_id),
            ).fetchall()
        for checksum, filename, count, first, last in chunks:
            if filename != f"{checksum}.jsonl.gz" or not (self.root / filename).is_file():
                raise ValueError("Missing or invalid raw manifest path; reconcile storage")
            compressed = (self.root / filename).read_bytes()
            if digest(compressed) != checksum:
                raise ValueError(f"Raw chunk checksum mismatch: {checksum}")
            with gzip.GzipFile(fileobj=BytesIO(compressed)) as data:
                contents = data.read(max(self.chunk_bytes, 16 * 1024**2) + 1)
            if len(contents) > max(self.chunk_bytes, 16 * 1024**2):
                raise ValueError("Raw chunk expansion limit")
            lines = contents.splitlines()
            if len(lines) != count:
                raise ValueError(f"Raw count mismatch: {checksum}")
            previous = first - 1
            for index, line in enumerate(lines):
                envelope = json.loads(line)
                seq = envelope["ingest_seq"]
                if ((envelope["run_id"], envelope["source_id"], envelope["connection_id"])
                        != (run_id, source_id, connection_id) or not previous < seq <= last
                        or (index == 0 and seq != first) or (index == count - 1 and seq != last)):
                    raise ValueError("Raw envelope does not match manifest stream")
                previous = seq
                yield f"{checksum}:{index}", envelope, payload_of(envelope)
