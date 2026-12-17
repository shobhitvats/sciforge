"""Protocol definitions for content-addressed scientific object storage."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol


@dataclass(frozen=True, slots=True)
class StoredBlob:
    """Metadata returned after persisting bytes into object storage."""

    sha256: str
    byte_size: int
    storage_backend: str
    storage_key: str


class ObjectStore(Protocol):
    """Abstract storage interface supporting LocalCAS and S3-compatible backends."""

    backend_name: str

    def put_stream(self, stream: BinaryIO) -> StoredBlob:
        """Stream bytes into content-addressed storage, returning SHA-256 metadata."""

    def put_bytes(self, data: bytes) -> StoredBlob:
        """Persist raw bytes into content-addressed storage."""

    def get_bytes(self, sha256: str) -> bytes:
        """Read entire blob into memory (use iter_chunks for large datasets)."""

    def iter_chunks(self, sha256: str, chunk_size: int = 1024 * 1024) -> Iterator[bytes]:
        """Yield blob contents in streaming chunks."""

    def exists(self, sha256: str) -> bool:
        """Return True if blob exists in storage."""

    def delete(self, sha256: str) -> None:
        """Remove blob from storage (caller must enforce ref_count == 0)."""

    def copy_to_path(self, sha256: str, dest: Path) -> Path:
        """Materialize blob at destination path for sandboxed workflow execution."""
