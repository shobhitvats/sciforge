"""Content-addressed object storage abstractions and local/optional S3 backends."""

from __future__ import annotations

from typing import Any

from .local_cas import LocalCASStore
from .protocol import ObjectStore, StoredBlob

S3ObjectStore: Any = None
try:  # Optional Enterprise S3 backend (excluded in standalone Apache-2.0 OSS export)
    from .s3_store import S3ObjectStore as _EnterpriseS3ObjectStore

    S3ObjectStore = _EnterpriseS3ObjectStore
except ImportError:
    pass

__all__ = ["LocalCASStore", "ObjectStore", "S3ObjectStore", "StoredBlob"]
