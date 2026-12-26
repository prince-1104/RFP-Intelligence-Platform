"""Local file storage must behave like R2, stay inside its folder and never run in production."""

import io
import json
from unittest.mock import Mock

import pytest
from platform_support import platform_settings
from pydantic import ValidationError

from rfp.cli import main
from rfp.search.errors import CacheUnavailable
from rfp.search.wiring import production_indexing_service
from rfp.storage import local
from rfp.storage.factory import build_storage
from rfp.storage.local import LocalStorage
from rfp.storage.r2 import CloudflareR2Storage, ObjectNotFound, StorageError
from rfp.workers.celery_app import create_celery

APP = "postgresql+psycopg://rfp_app:app-secret@localhost:5432/rfp"
KEY = "bids/one/source.pdf"


def local_settings(folder, **values):
    options = {"storage_backend": "local", "local_storage_signing_key": "test-only", **values}
    return platform_settings(APP, local_storage_dir=folder, **options)


@pytest.fixture
def storage(tmp_path):
    return LocalStorage(local_settings(tmp_path / "store"))


def put(storage, key=KEY, data=b"%PDF-one"):
    storage.upload(
        key, io.BytesIO(data), content_type="application/pdf", metadata={"sha256": "abc"}
    )


def read(storage, key=KEY):
    target = io.BytesIO()
    storage.download(key, target)
    return target.getvalue()


def files(storage):
    return sorted(path.name for path in storage.root.rglob("*") if path.is_file())


def test_upload_download_head_delete(storage):
    put(storage)
    assert read(storage) == b"%PDF-one"
    head = storage.head(KEY)
    assert head["size"] == 8 and head["content_type"] == "application/pdf"
    assert head["metadata"] == {"sha256": "abc"} and head["etag"]
    assert files(storage) == ["source.pdf", "source.pdf.metadata.json"]
    put(storage, data=b"second")
    assert read(storage) == b"second" and storage.head(KEY)["size"] == 6
    storage.delete(KEY)
    assert files(storage) == []


def test_missing_object(storage):
    with pytest.raises(ObjectNotFound):
        read(storage)
    with pytest.raises(ObjectNotFound):
        storage.head(KEY)
    storage.delete(KEY)  # like R2, deleting twice is not an error


def test_failed_upload_keeps_the_old_object_and_no_temporary_file(storage):
    put(storage)
    before = storage.head(KEY)
    body = Mock(read=Mock(side_effect=[b"partial", OSError("private path")]))
    with pytest.raises(StorageError) as raised:
        storage.upload(KEY, body, content_type="text/html")
    assert "private" not in str(raised.value)
    assert read(storage) == b"%PDF-one" and storage.head(KEY) == before
    assert files(storage) == ["source.pdf", "source.pdf.metadata.json"]


@pytest.mark.parametrize(
    "key",
    [
        "../outside.pdf",
        "bids/../../outside.pdf",
        "/etc/passwd",
        "bids//source.pdf",
        "..\\outside.pdf",
        "C:/outside.pdf",
        "bids/source.pdf:stream",
        "bids/source.pdf.metadata.json",
        "",
    ],
)
def test_unsafe_key_is_refused_by_every_operation(storage, key):
    (storage.root.parent / "outside.pdf").write_bytes(b"outside")
    for operation in (put, read, LocalStorage.head, LocalStorage.delete, LocalStorage.presign):
        with pytest.raises(ValueError):
            operation(storage, key)
    assert (storage.root.parent / "outside.pdf").read_bytes() == b"outside"


def test_link_out_of_the_folder_is_refused(storage, tmp_path):
    put(storage)
    outside = tmp_path / "outside"
    outside.mkdir()
    (storage.root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        put(storage, "link/file.pdf")
    assert list(outside.iterdir()) == []


def test_presigned_url_expires(storage, monkeypatch):
    clock = Mock(return_value=1000.0)
    monkeypatch.setattr(local.time, "time", clock)
    url = storage.presign("bids/one/file name.pdf", 60)
    assert url.startswith("/internal/storage/bids/one/file%20name.pdf?")
    clock.return_value = 1059.9
    assert storage.verify_presigned(url) == "bids/one/file name.pdf"
    clock.return_value = 1060.0
    with pytest.raises(StorageError, match="expired"):
        storage.verify_presigned(url)
    for expires in (0, 3601):
        with pytest.raises(ValueError, match="between 1 and 3600"):
            storage.presign(KEY, expires)


def test_changed_presigned_url_is_refused(storage, tmp_path, monkeypatch):
    monkeypatch.setattr(local.time, "time", lambda: 1000.0)
    url = storage.presign(KEY, 60)
    changed = [
        url.replace("bids/one", "bids/two"),
        url.replace("expires=1060", "expires=9060"),
        url[:-1] + ("0" if url[-1] != "0" else "1"),
        url.partition("&signature")[0],
        url.partition("?")[0],
        url.replace("/internal/storage/", "/other/"),
    ]
    for value in changed:
        assert value != url
        with pytest.raises(StorageError, match="not valid"):
            storage.verify_presigned(value)
    other = LocalStorage(local_settings(tmp_path, local_storage_signing_key="another"))
    with pytest.raises(StorageError, match="not valid"):
        other.verify_presigned(url)


def test_presign_needs_a_signing_key(tmp_path):
    unsigned = LocalStorage(local_settings(tmp_path, local_storage_signing_key=""))
    with pytest.raises(ValueError, match="LOCAL_STORAGE_SIGNING_KEY"):
        unsigned.presign(KEY)


def test_settings_refuse_local_storage_in_prod(tmp_path):
    with pytest.raises(ValidationError, match="not allowed when APP_ENV=prod"):
        local_settings(tmp_path, app_env="prod")
    assert platform_settings(APP, app_env="prod").storage_backend == "r2"
    with pytest.raises(ValidationError):
        local_settings(tmp_path, storage_backend="disk")


def test_factory_refuses_local_storage_in_prod(tmp_path):
    # model_copy skips validation, so this reaches the factory's own check.
    settings = local_settings(tmp_path).model_copy(update={"app_env": "prod"})
    with pytest.raises(ValueError, match="not allowed when APP_ENV=prod"):
        build_storage(settings)


def test_factory_builds_the_selected_storage(tmp_path):
    assert isinstance(build_storage(local_settings(tmp_path)), LocalStorage)
    with pytest.raises(ValueError, match="Complete R2"):
        build_storage(platform_settings(APP))
    configured = platform_settings(
        APP,
        r2_account_id="a" * 32,
        r2_bucket_name="test",
        r2_access_key_id="testing",
        r2_secret_access_key="testing",
    )
    assert isinstance(build_storage(configured), CloudflareR2Storage)


@pytest.mark.parametrize(
    "task,target",
    [
        ("rfp.ingest", "rfp.ingestion.service.process_job"),
        ("rfp.chunk", "rfp.chunking.service.process_chunks"),
    ],
)
def test_worker_tasks_use_the_factory(tmp_path, monkeypatch, task, target):
    # Celery shares task functions between the apps of one test process, so the settings a task
    # sees can come from another test. Check the call to the factory instead.
    selected = object()
    monkeypatch.setattr("rfp.storage.factory.build_storage", lambda settings: selected)
    process = Mock(return_value={"state": "succeeded"})
    monkeypatch.setattr(target, process)
    create_celery(local_settings(tmp_path)).tasks[task].run("00000000-0000-0000-0000-000000000001")
    assert process.call_args.args[3] is selected


def test_cli_and_indexing_use_the_selected_storage(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("rfp.search.wiring.shared_runtime", Mock())
    monkeypatch.setattr("rfp.search.wiring.create_qdrant_client", Mock())
    service = production_indexing_service(local_settings(tmp_path), Mock())
    assert isinstance(service.cache.storage, LocalStorage)
    with pytest.raises(CacheUnavailable, match="r2_not_configured"):
        production_indexing_service(platform_settings(APP), Mock())

    monkeypatch.setattr("rfp.cli.get_settings", lambda: local_settings(tmp_path))
    register = Mock(side_effect=ValueError("stop"))
    monkeypatch.setattr("rfp.ingestion.service.register_folder", register)
    assert main(["ingest-folder", "--path", str(tmp_path)]) == 1
    assert isinstance(register.call_args.args[3], LocalStorage)
    assert json.loads(capsys.readouterr().err)["error"] == "operation_failed"
