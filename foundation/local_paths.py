"""Resolve manifest paths only under the operator's authorized storage root."""

from pathlib import Path, PurePosixPath, PureWindowsPath


def manifest_relative(path, recorded_root=None):
    value = str(path)
    if not value or "\x00" in value:
        raise ValueError("Empty or invalid storage reference")
    windows = PureWindowsPath(value)
    posix = PurePosixPath(value)
    if windows.drive or "\\" in value:
        ref = windows
        constructor = PureWindowsPath
    else:
        ref = posix
        constructor = PurePosixPath
    if ".." in ref.parts:
        raise ValueError("Parent traversal in storage reference")
    if ref.is_absolute():
        if recorded_root is None:
            raise ValueError("Absolute storage reference requires an original root")
        base = constructor(str(recorded_root))
        if not base.is_absolute() or ".." in base.parts:
            raise ValueError("Invalid original manifest root")
        try:
            ref = ref.relative_to(base)
        except ValueError:
            raise ValueError("Reference outside the original manifest root") from None
    if ref.anchor or not ref.parts:
        raise ValueError("Expected a path below the storage root")
    return Path(*ref.parts)


def authorized_path(root, path, *, recorded_root=None, file=True, exists=True):
    root = Path(root).resolve(strict=True)
    relative = manifest_relative(path, recorded_root)
    candidate = root / relative
    cursor = root
    for component in relative.parts:
        cursor /= component
        if cursor.is_symlink():
            raise ValueError("Symbolic links are not allowed in storage references")
    resolved = candidate.resolve(strict=exists)
    if not resolved.is_relative_to(root) or (exists and file and not resolved.is_file()):
        raise ValueError("Storage reference outside the authorized root or not a file")
    return resolved
