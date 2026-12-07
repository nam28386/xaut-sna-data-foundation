"""Immutable, checksummed JSONL chunks with a SQLite manifest."""

from contextlib import closing, contextmanager
from dataclasses import dataclass
from base64 import b64decode, b64encode
import gzip
from hashlib import sha256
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


def publish_file(path, payload):
    """Publish a complete immutable file within one filesystem."""
    with NamedTemporaryFile(dir=path.parent, prefix=".staging-", delete=False) as staging:
        temporary = Path(staging.name)
        try:
            staging.write(payload)
            staging.flush()
            os.fsync(staging.fileno())
            try:
                os.link(temporary, path)
            except FileExistsError:
                if path.stat().st_size != len(payload) or path.read_bytes() != payload:
                    raise ValueError(f"Immutable path collision: {path}") from None
            fd = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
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
    def __init__(self, root, *, namespace, quota_bytes, chunk_bytes, permission_status, retention_policy):
        if namespace not in {"synthetic", "real"} or not permission_status or not retention_policy:
            raise ValueError("Storage namespace, permission and retention are required")
        if namespace == "real" and permission_status != "authorized":
            raise ValueError("Real data requires explicit storage authorization")
        if not 0 < chunk_bytes <= quota_bytes:
            raise ValueError("Invalid storage limits")
        storage = Path(root).resolve() / namespace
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
        with self.connect() as db:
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

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.database, timeout=5)) as db, db:
            yield db

    def check_capacity(self, extra_bytes, *, reserve_bytes=0):
        seen = set()
        used = 0
        directories = [self.root.parent]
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
            raise ValueError("Unified storage quota exceeded")

    def publish_normalized(self, path, payload):
        expected = self.root.parent / "normalized"
        target = Path(path).absolute()
        if not target.is_relative_to(expected) or target.resolve() != target:
            raise ValueError("Normalized output must remain in its storage namespace")
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self.check_capacity(0 if target.exists() else len(payload))
            publish_file(target, payload)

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
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute("SELECT 1 FROM chunks WHERE sha256 = ?", (checksum,)).fetchone():
                if digest(path.read_bytes()) != checksum:
                    raise ValueError(f"Existing raw chunk failed checksum: {checksum}")
                return checksum
            previous = db.execute(
                """SELECT MAX(seq_last) FROM chunks
                   WHERE run_id = ? AND source_id = ? AND connection_id = ?""", first_stream
            ).fetchone()[0]
            if previous is not None and first.ingest_seq <= previous:
                raise ValueError("Raw chunk overlaps committed ingest sequences")
            # Leave space for SQLite journal pages during manifest publication.
            page_size = db.execute("PRAGMA page_size").fetchone()[0]
            self.check_capacity(0 if path.exists() else len(compressed), reserve_bytes=16 * page_size)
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
        with self.connect() as db:
            chunks = db.execute(
                """SELECT sha256, path, records FROM chunks WHERE run_id = ?
                   AND source_id = ? AND connection_id = ? ORDER BY seq_first""",
                (run_id, source_id, connection_id),
            ).fetchall()
        for checksum, filename, count in chunks:
            compressed = (self.root / filename).read_bytes()
            if digest(compressed) != checksum:
                raise ValueError(f"Raw chunk checksum mismatch: {checksum}")
            lines = gzip.decompress(compressed).splitlines()
            if len(lines) != count:
                raise ValueError(f"Raw count mismatch: {checksum}")
            for index, line in enumerate(lines):
                envelope = json.loads(line)
                yield f"{checksum}:{index}", envelope, payload_of(envelope)
