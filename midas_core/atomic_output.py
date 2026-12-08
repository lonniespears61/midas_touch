"""Publish complete JSON files without overwriting prior results."""
import json
import os
import tempfile
from pathlib import Path


def write_json_new(path, value):
    path = Path(path)
    payload = json.dumps(value, indent=2, allow_nan=False)
    fd, temporary = tempfile.mkstemp(dir=path.parent, prefix=".midas-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
        # Windows rename refuses an existing destination; POSIX rename replaces it.
        if os.name == "nt":
            os.rename(temporary, path)
            temporary = None
        else:
            os.link(temporary, path)
    finally:
        if temporary is not None:
            os.unlink(temporary)
