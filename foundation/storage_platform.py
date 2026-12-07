"""Filesystem primitives required by the Foundation's publication protocol."""

from contextlib import contextmanager
import os
import sys

SUPPORTED = {"linux"}  # WSL2 exposes the Linux API; use its Linux filesystem.


def require_storage_platform(platform=None):
    if (platform or sys.platform) not in SUPPORTED:
        raise RuntimeError("Kho XAUT cần Linux hoặc WSL2 trên filesystem Linux; Windows native chưa được kiểm chứng.")


@contextmanager
def writer_lock(path):
    require_storage_platform()
    from fcntl import LOCK_EX, flock

    fd = os.open(path, os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "rb") as handle:
        flock(handle, LOCK_EX)
        yield


def sync_directory(path):
    require_storage_platform()
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
