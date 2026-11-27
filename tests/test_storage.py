from app.config import Settings
from app.main import create_app
from app.storage import get_storage


def test_storage_creates_runtime_directories(tmp_path):
    storage = get_storage(Settings(WORKDIR=tmp_path))

    assert storage.uploads_dir.exists()
    assert storage.previews_dir.exists()
    assert storage.exports_dir.exists()


def test_storage_generates_ids_and_paths(tmp_path):
    storage = get_storage(Settings(WORKDIR=tmp_path))
    job_id = storage.new_job_id()
    export_id = storage.new_export_id()

    assert job_id.startswith("job_")
    assert export_id.startswith("export_")
    assert storage.source_path(job_id, "document.pdf").name == "document.pdf"


def test_app_start_removes_runtime_files_from_previous_process(tmp_path):
    settings = Settings(WORKDIR=tmp_path)
    storage = get_storage(settings)
    source_path = storage.prepare_job_source_path("job_orphan", "old.pdf")
    source_path.write_bytes(b"%PDF-old")
    export_dir = storage.prepare_export_dir("export_orphan")
    (export_dir / "old.pdf").write_bytes(b"%PDF-old")
    preview_dir = storage.preview_dir("job_orphan")
    preview_dir.mkdir(parents=True)
    (preview_dir / "page-1.png").write_bytes(b"old")

    create_app(settings)

    assert list(storage.uploads_dir.iterdir()) == []
    assert list(storage.previews_dir.iterdir()) == []
    assert list(storage.exports_dir.iterdir()) == []
