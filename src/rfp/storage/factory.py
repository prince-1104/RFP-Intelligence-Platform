"""Choose the object store named in the settings."""

from rfp.core.config import Settings
from rfp.storage.r2 import Storage


def build_storage(settings: Settings) -> Storage:
    if settings.storage_backend == "r2":
        from rfp.storage.r2 import CloudflareR2Storage

        return CloudflareR2Storage(settings)
    if settings.app_env == "prod":
        raise ValueError("STORAGE_BACKEND=local is not allowed when APP_ENV=prod")
    from rfp.storage.local import LocalStorage

    return LocalStorage(settings)
