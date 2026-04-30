"""
Document storage abstraction.

Providers
---------
- ``local`` (default) — writes to ``/app/uploads`` on the container disk.
- ``s3`` — uploads to AWS S3 via boto3, returns presigned download URLs.

Switching providers is environment-driven so the dev experience does not
require AWS keys.

Environment
-----------
- ``STORAGE_PROVIDER``        = "local" | "s3"        (default "local")
- ``STORAGE_LOCAL_DIR``       = local dir              (default "/app/uploads")
- ``S3_BUCKET``               = bucket name (s3)
- ``AWS_REGION``              = e.g. "us-east-1"
- ``AWS_ACCESS_KEY_ID``       = key id (or use IAM role)
- ``AWS_SECRET_ACCESS_KEY``   = secret
- ``S3_PRESIGN_TTL_SECONDS``  = signed URL ttl, default 300

The service exposes ``put``, ``open_stream``, ``delete``, and ``signed_url``.
For local mode ``signed_url`` returns ``None`` so callers know to stream the
file via the API instead.
"""
from __future__ import annotations

import logging
import os
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

logger = logging.getLogger("biddingplatform.storage")


@dataclass
class StoredObject:
    storage_key: str       # path relative to bucket / dir
    provider: str
    size: int
    content_type: str


class StorageService:
    def __init__(self) -> None:
        self.provider = (os.environ.get("STORAGE_PROVIDER") or "local").lower().strip()
        self.local_dir = Path(os.environ.get("STORAGE_LOCAL_DIR") or "/app/uploads")
        self.local_dir.mkdir(parents=True, exist_ok=True)

        # S3 config
        self.bucket = os.environ.get("S3_BUCKET") or ""
        self.region = os.environ.get("AWS_REGION") or "us-east-1"
        self.presign_ttl = int(os.environ.get("S3_PRESIGN_TTL_SECONDS") or "300")
        self._s3 = None
        if self.provider == "s3":
            self._init_s3()

    # ------------------------------------------------------------------ s3
    def _init_s3(self) -> None:
        try:
            import boto3  # noqa: WPS433 (lazy)
            self._s3 = boto3.client("s3", region_name=self.region)
            if not self.bucket:
                logger.warning("STORAGE_PROVIDER=s3 but S3_BUCKET unset — falling back to local")
                self.provider = "local"
        except Exception:
            logger.exception("Failed to init S3 client — falling back to local")
            self.provider = "local"

    # ----------------------------------------------------------------- API
    async def put(self, *, content: bytes, original_name: str, content_type: str, prefix: str = "documents") -> StoredObject:
        ext = Path(original_name).suffix
        key = f"{prefix}/{uuid.uuid4()}{ext}"

        if self.provider == "s3" and self._s3 is not None:
            self._s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=content,
                ContentType=content_type,
                # Do NOT set ACL — modern buckets reject ACLs. Use bucket policy / signed URLs.
            )
            return StoredObject(storage_key=key, provider="s3", size=len(content), content_type=content_type)

        # local
        path = self.local_dir / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return StoredObject(storage_key=key, provider="local", size=len(content), content_type=content_type)

    def open_path(self, storage_key: str) -> Optional[Path]:
        """Return a local file path if available (local provider only)."""
        if self.provider != "local":
            return None
        p = self.local_dir / storage_key
        return p if p.exists() else None

    def signed_url(self, storage_key: str, *, filename: Optional[str] = None) -> Optional[str]:
        """Return a short-lived signed URL (s3 only)."""
        if self.provider != "s3" or self._s3 is None:
            return None
        params = {"Bucket": self.bucket, "Key": storage_key}
        if filename:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        try:
            return self._s3.generate_presigned_url(
                "get_object", Params=params, ExpiresIn=self.presign_ttl,
            )
        except Exception:
            logger.exception("presign failed")
            return None

    async def delete(self, storage_key: str) -> None:
        if self.provider == "s3" and self._s3 is not None:
            try:
                self._s3.delete_object(Bucket=self.bucket, Key=storage_key)
            except Exception:
                logger.exception("s3 delete failed")
            return
        # local
        p = self.local_dir / storage_key
        try:
            if p.exists():
                p.unlink()
        except Exception:
            logger.exception("local delete failed")
