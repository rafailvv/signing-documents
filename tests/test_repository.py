from os import utime

from app.models import DocumentJob, ExportResult, ExportType, ExportedFile
from app.repository import JobRepository


def test_repository_prunes_old_jobs_and_exports(tmp_path):
    repository = JobRepository()
    old_source = tmp_path / "old.pdf"
    current_source = tmp_path / "current.pdf"
    old_export = tmp_path / "old.zip"
    for path in (old_source, current_source, old_export):
        path.write_bytes(b"data")
    utime(old_source, (100, 100))
    utime(old_export, (100, 100))
    utime(current_source, (9_900, 9_900))

    repository.add(DocumentJob(job_id="old", filename="old.pdf", source_path=old_source))
    repository.add(
        DocumentJob(job_id="current", filename="current.pdf", source_path=current_source)
    )
    repository.add_export(
        ExportResult(
            export_id="old_export",
            type=ExportType.ZIP,
            path=old_export,
            files=[ExportedFile(job_id="old", output_filename="old.pdf")],
        )
    )

    stale_jobs, stale_exports = repository.prune_stale(
        max_age_seconds=1_000,
        now=10_000,
    )

    assert stale_jobs == ["old"]
    assert stale_exports == ["old_export"]
    assert repository.get("old") is None
    assert repository.get("current") is not None
    assert repository.get_export("old_export") is None
