import hashlib
import os
import tempfile
from pathlib import Path


def store_raw(root: Path, content: bytes) -> tuple[str, str]:
    digest = hashlib.sha256(content).hexdigest()
    root.mkdir(parents=True, exist_ok=True)
    path = root / digest
    if path.exists():
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Archive integrity failure")
        return digest, str(path)
    fd, temporary = tempfile.mkstemp(dir=root)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        # Hard-link publication never overwrites an existing content object.
        try:
            os.link(temporary, path)
        except FileExistsError:
            if path.read_bytes() != content:
                raise ValueError("Archive integrity failure") from None
    finally:
        Path(temporary).unlink(missing_ok=True)
    return digest, str(path)
