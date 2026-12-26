"""Object storage in a local folder, for development and tests only."""

import hashlib
import hmac
import json
import tempfile
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from rfp.core.config import Settings
from rfp.storage.r2 import ObjectNotFound, StorageError, validate_key

METADATA_SUFFIX = ".metadata.json"
URL_PREFIX = "/internal/storage/"
BLOCK_SIZE = 1024 * 1024


@contextmanager
def file_errors() -> Iterator[None]:
    """Hide file system detail, such as paths, behind the shared storage errors."""
    try:
        yield
    except FileNotFoundError:
        raise ObjectNotFound("Object not found") from None
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise StorageError("Object store operation failed") from None


class LocalStorage:
    """Keeps each object as a file, with its content type and metadata in a JSON file beside it."""

    def __init__(self, settings: Settings):
        self.root = settings.local_storage_dir.resolve()
        self.signing_key = settings.local_storage_signing_key.get_secret_value().encode()

    def _path(self, key: str) -> Path:
        # A colon means a drive or hidden stream on Windows. The suffix marks our metadata files.
        if ":" in validate_key(key) or key.lower().endswith(METADATA_SUFFIX):
            raise ValueError("Object key is not allowed in local storage")
        with file_errors():
            path = (self.root / key).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Object key must stay inside the storage folder")
        return path

    def upload(
        self,
        key: str,
        body: BinaryIO,
        *,
        content_type: str,
        metadata: Mapping[str, str] | None = None,
    ) -> None:
        path = self._path(key)
        with file_errors():
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(dir=path.parent, prefix=".upload-") as folder:
                new_object, new_metadata = Path(folder, "object"), Path(folder, "metadata")
                digest = hashlib.sha256()
                with new_object.open("wb") as stream:
                    while block := body.read(BLOCK_SIZE):
                        digest.update(block)
                        stream.write(block)
                description = {
                    "content_type": content_type,
                    "metadata": dict(metadata or {}),
                    "etag": f'"{digest.hexdigest()}"',
                }
                new_metadata.write_text(json.dumps(description), encoding="utf-8")
                # The object appears last, so a new object is never visible without its metadata.
                new_metadata.replace(_metadata_path(path))
                new_object.replace(path)

    def download(self, key: str, target: BinaryIO) -> None:
        path = self._path(key)
        with file_errors(), path.open("rb") as source:
            while block := source.read(BLOCK_SIZE):
                target.write(block)

    def head(self, key: str) -> dict[str, Any]:
        path = self._path(key)
        with file_errors():
            size = path.stat().st_size
            description = json.loads(_metadata_path(path).read_text(encoding="utf-8"))
            return {"size": size, **description}

    def delete(self, key: str) -> None:
        path = self._path(key)
        with file_errors():
            path.unlink(missing_ok=True)
            _metadata_path(path).unlink(missing_ok=True)

    def presign(self, key: str, expires: int = 300) -> str:
        self._path(key)
        if not 1 <= expires <= 3600:
            raise ValueError("Presigned URL expiry must be between 1 and 3600 seconds")
        expiry = str(int(time.time()) + expires)
        query = urlencode({"expires": expiry, "signature": self._signature(key, expiry)})
        return f"{URL_PREFIX}{quote(key)}?{query}"

    def verify_presigned(self, url: str) -> str:
        """Return the object key of a URL made by presign. Refuse an expired or changed URL."""
        parts = urlsplit(url)
        query = parse_qs(parts.query)
        expiry, signature = query.get("expires", [""])[0], query.get("signature", [""])[0]
        key = unquote(parts.path.removeprefix(URL_PREFIX))
        expected = self._signature(key, expiry)
        if not parts.path.startswith(URL_PREFIX) or not hmac.compare_digest(
            signature.encode(), expected.encode()
        ):
            raise StorageError("Presigned URL is not valid")
        if time.time() >= int(expiry):
            raise StorageError("Presigned URL has expired")
        self._path(key)
        return key

    def _signature(self, key: str, expiry: str) -> str:
        if not self.signing_key:
            raise ValueError("LOCAL_STORAGE_SIGNING_KEY is required for presigned URLs")
        return hmac.new(self.signing_key, f"{expiry}\n{key}".encode(), hashlib.sha256).hexdigest()


def _metadata_path(path: Path) -> Path:
    return path.with_name(path.name + METADATA_SUFFIX)
