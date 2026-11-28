"""A helper for tests that need the reader to keep some projects."""

from sqlmodel import Session

from spyglass_service.radar.projects import save_project_directory


def keep_projects(engine, *names: str) -> None:
    """Make the reader's kept projects exactly `names`, each typed by hand with no description."""
    with Session(engine) as session:
        save_project_directory(session, [{"name": name} for name in names])
