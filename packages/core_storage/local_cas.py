"""Local filesystem content-addressed object store (zero extra daemon RAM)."""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO

from .protocol import StoredBlob


class LocalCASStore:
    """Content-addressed SHA-256 store on local disk (<root>/sha256/<prefix>/<hash>)."""

    backend_name = "local_cas"

    def __init__(self, root_dir: Path | str) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _key_for(self, sha256: str) -> str:
        clean = sha256.lower()
        return f"sha256/{clean[:2]}/{clean}"

    def _path_for(self, sha256: str) -> Path:
        clean = sha256.lower()
        if len(clean) != 64 or not all(c in "0123456789abcdef" for c in clean):
            raise ValueError(f"Invalid SHA-256 digest: {sha256}")
        return self.root_dir / "sha256" / clean[:2] / clean

    def put_stream(self, stream: BinaryIO, chunk_size: int = 1024 * 1024) -> StoredBlob:
        """Stream bytes to a temporary file, compute SHA-256, and atomically move into CAS."""
        hasher = hashlib.sha256()
        total = 0
        tmp_dir = self.root_dir / ".tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=tmp_dir, prefix="cas_")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as handle:
                while chunk := stream.read(chunk_size):
                    hasher.update(chunk)
                    handle.write(chunk)
                    total += len(chunk)
            digest = hasher.hexdigest()
            target = self._path_for(digest)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                tmp_path.unlink(missing_ok=True)
            else:
                os.replace(tmp_path, target)
            return StoredBlob(
                sha256=digest,
                byte_size=total,
                storage_backend=self.backend_name,
                storage_key=self._key_for(digest),
            )
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise

    def put_bytes(self, data: bytes) -> StoredBlob:
        """Persist in-memory bytes into CAS."""
        import io

        return self.put_stream(io.BytesIO(data))

    def get_bytes(self, sha256: str) -> bytes:
        path = self._path_for(sha256)
        if not path.exists():
            raise FileNotFoundError(f"Blob not found: {sha256}")
        return path.read_bytes()

    def iter_chunks(self, sha256: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        path = self._path_for(sha256)
        if not path.exists():
            raise FileNotFoundError(f"Blob not found: {sha256}")
        with path.open("rb") as handle:
            while chunk := handle.read(chunk_size):
                yield chunk

    def exists(self, sha256: str) -> bool:
        return self._path_for(sha256).exists()

    def delete(self, sha256: str) -> None:
        self._path_for(sha256).unlink(missing_ok=True)

    def copy_to_path(self, sha256: str, dest: Path) -> Path:
        src = self._path_for(sha256)
        if not src.exists():
            raise FileNotFoundError(f"Blob not found: {sha256}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest)
        return dest
