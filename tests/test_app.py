"""Tests for the FastAPI application factory: health, shutdown, SPA stub, lifespan."""

import importlib.util
import shutil
import time
from pathlib import Path

from fastapi.testclient import TestClient

from spyglass_service import __version__, browser_gate, child_processes
from spyglass_service.app import create_app
from spyglass_service.config import Settings


def make_settings(tmp_path: Path) -> Settings:
    """Settings pointing all writable paths into the test's temp directory."""
    return Settings(_env_file=None, data_dir=tmp_path / "data")


def test_health_reports_ok_and_version(tmp_path: Path) -> None:
    """The plugin's supervision loop polls /api/health; it must report ok + version."""
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok", "version": __version__, "db": "ok", "started_by": "developer"}


def test_health_reports_the_plugin_when_the_plugin_started_it(tmp_path: Path) -> None:
    """The service says who started it, so a session never replaces a developer's own run."""
    app = create_app(make_settings(tmp_path), started_by="plugin")
    with TestClient(app) as client:
        assert client.get("/api/health").json()["started_by"] == "plugin"


def test_start_never_pulls_a_database_from_the_old_data_folder(tmp_path: Path, monkeypatch) -> None:
    """Starting the service moves no database into its data folder. The old relocation code is
    gone (so a later data-folder check cannot be bypassed by a silent move), start-up makes no
    file move into an empty data folder, and a database sitting beside it stays untouched. The
    assertions are structural because the old code bound its folder lookup at import time, which
    a patched lookup could not reach."""
    assert importlib.util.find_spec("spyglass_service.migrate_data_dir") is None
    legacy = tmp_path / "legacy"
    legacy.mkdir()
    (legacy / "spyglass.db").write_bytes(b"old")
    moves: list[tuple] = []
    monkeypatch.setattr(shutil, "move", lambda *args, **kwargs: moves.append(args))
    app = create_app(make_settings(tmp_path / "data"))
    with TestClient(app):
        pass
    assert moves == []
    assert (legacy / "spyglass.db").read_bytes() == b"old"


def _fake_extension(root: Path) -> Path:
    """A one-file stand-in for the browser extension's source folder."""
    source = root / "extension-source"
    source.mkdir()
    (source / "manifest.json").write_text('{"version": "1.0.0"}', encoding="utf-8")
    return source


def test_start_keeps_a_copy_of_the_extension_with_the_address_and_key(
    tmp_path: Path, monkeypatch
) -> None:
    """Starting the service writes the extension's copy and its config into the data folder."""
    import json

    from spyglass_service import app as app_module
    from spyglass_service.radar.import_key import button_key

    source = _fake_extension(tmp_path)
    monkeypatch.setattr(app_module, "bundled", lambda name: source)
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", port=7791)
    app = create_app(settings, skip_claude_worker=True, skip_fetch_worker=True)
    with TestClient(app):
        pass
    config = json.loads(
        (tmp_path / "data" / "browser-extension" / "spyglass-config.json").read_text("utf-8")
    )
    assert config["address"] == "http://127.0.0.1:7791"
    assert config["key"] == button_key(tmp_path / "data")


def test_a_failed_extension_copy_does_not_stop_the_service(tmp_path: Path, monkeypatch) -> None:
    """The copy is a convenience: an OSError while making it is logged and start-up goes on."""
    from spyglass_service import app as app_module

    def refuse(*args, **kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(app_module, "sync_extension_copy", refuse)
    app = create_app(make_settings(tmp_path), skip_claude_worker=True, skip_fetch_worker=True)
    with TestClient(app) as client:
        assert client.get("/api/health").json()["status"] == "ok"


def test_teardown_stops_claude_runs_first(tmp_path: Path, monkeypatch) -> None:
    """The stop order and limits keep the whole shutdown inside eight seconds: the Claude job
    worker goes first (2 s), then the radar scheduler (2 s), then the fetch worker (1 s)."""
    calls: list[tuple[str, float]] = []

    class FakeJobWorker:
        def stop(self, timeout: float = 5.0) -> None:
            calls.append(("job", timeout))

    class FakeScheduler:
        def stop(self, wait_seconds: float = 15) -> bool:
            calls.append(("scheduler", wait_seconds))
            return True

    class FakeFetchWorker:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def stop(self, timeout: float = 5.0) -> None:
            calls.append(("fetch", timeout))

    monkeypatch.setattr("spyglass_service.app.FetchWorker", FakeFetchWorker)
    app = create_app(make_settings(tmp_path), claude_worker=FakeJobWorker(), skip_claude_worker=True,
                     skip_fetch_worker=True)
    with TestClient(app):
        app.state.radar_scheduler = FakeScheduler()
    assert calls == [("job", 2.0), ("scheduler", 2.0), ("fetch", 1.0)]


def test_teardown_ends_registered_claude_processes_before_the_job_worker(
        tmp_path: Path, monkeypatch) -> None:
    """A judging call or a streaming reply runs Claude outside the job worker. The process ends
    with a hard exit that does not end children on Windows, so the stop ends every registered
    process first, before any worker is waited for."""
    calls: list[str] = []

    class FakeProc:
        def poll(self) -> None:
            return None

    class FakeJobWorker:
        def stop(self, timeout: float = 5.0) -> None:
            calls.append("job")

    class FakeFetchWorker:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def stop(self, timeout: float = 5.0) -> None:
            calls.append("fetch")

    registry = child_processes.ChildRegistry(kill=lambda proc: calls.append("kill"))
    monkeypatch.setattr(child_processes, "CHILDREN", registry)
    monkeypatch.setattr("spyglass_service.app.FetchWorker", FakeFetchWorker)
    app = create_app(make_settings(tmp_path), claude_worker=FakeJobWorker(), skip_claude_worker=True,
                     skip_fetch_worker=True)
    with TestClient(app):
        assert child_processes.register(FakeProc()) is True
    assert calls == ["kill", "job", "fetch"]
    assert child_processes.register(FakeProc()) is False  # a late one is ended at once
    assert calls == ["kill", "job", "fetch", "kill"]


def test_teardown_overlaps_the_child_kills_with_the_worker_stops(tmp_path: Path, monkeypatch) -> None:
    """The kills start first and run while the job worker, the scheduler and the fetch worker
    stop; they are joined last, before the engine is disposed. A slow kill (0.9 s) therefore
    adds nothing to the workers' waits, and the shutdown stays inside eight seconds."""
    events: list[tuple[str, float]] = []

    def note(name: str) -> None:
        events.append((name, time.monotonic()))

    class FakeProc:
        def poll(self) -> None:
            return None

    def slow_kill(proc: FakeProc) -> None:
        time.sleep(0.9)
        note("kill done")

    class RecordingRegistry(child_processes.ChildRegistry):
        def start_kill_all(self):
            note("kills started")
            run = super().start_kill_all()

            class Join:
                def join(self) -> int:
                    note("join")
                    ended = run.join()
                    note("joined")
                    return ended

            return Join()

    class FakeJobWorker:
        def stop(self, timeout: float = 5.0) -> None:
            note("job")

    class FakeScheduler:
        def stop(self, wait_seconds: float = 15) -> bool:
            note("scheduler")
            return True

    class FakeFetchWorker:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def stop(self, timeout: float = 5.0) -> None:
            note("fetch")

    monkeypatch.setattr(child_processes, "CHILDREN", RecordingRegistry(kill=slow_kill))
    monkeypatch.setattr("spyglass_service.app.FetchWorker", FakeFetchWorker)
    app = create_app(make_settings(tmp_path), claude_worker=FakeJobWorker(), skip_claude_worker=True,
                     skip_fetch_worker=True)
    with TestClient(app):
        app.state.radar_scheduler = FakeScheduler()
        child_processes.register(FakeProc())
    names = [name for name, _ in events]
    assert [n for n in names if n != "kill done"] == [
        "kills started", "job", "scheduler", "fetch", "join", "joined"]
    at = dict(events)
    assert at["fetch"] - at["kills started"] < 0.5  # the workers did not wait for the kill
    assert at["joined"] >= at["kill done"]  # the join waited for it, inside its 1 s cap


def test_health_reports_degraded_on_corrupt_db(tmp_path: Path) -> None:
    """A malformed DB is surfaced via /api/health (still 200) rather than crash-looping."""
    settings = make_settings(tmp_path)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    settings.db_path.write_bytes(b"this is not a sqlite database " * 10)
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "degraded"
    assert body["db"] == "unhealthy"


def test_refresh_refused_on_corrupt_db(tmp_path: Path) -> None:
    """A degraded DB refuses /api/refresh with 409 so writes/backup never hit it."""
    settings = make_settings(tmp_path)
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    settings.db_path.write_bytes(b"this is not a sqlite database " * 10)
    app = create_app(settings)
    with TestClient(app) as client:
        response = client.post("/api/refresh")
    assert response.status_code == 409


def test_lifespan_initializes_the_database(tmp_path: Path) -> None:
    """Starting the app creates the SQLite database inside the configured data dir."""
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app):
        pass
    assert settings.db_path.exists()


def test_shutdown_endpoint_invokes_the_registered_handler(tmp_path: Path) -> None:
    """POST /api/shutdown asks the host process to stop (used by the Obsidian plugin)."""
    calls: list[str] = []
    app = create_app(make_settings(tmp_path), shutdown_handler=lambda: calls.append("stop"))
    with TestClient(app) as client:
        response = client.post("/api/shutdown")
    assert response.status_code == 202
    assert calls == ["stop"]


def test_root_serves_placeholder_when_no_spa_build_exists(tmp_path: Path) -> None:
    """Without a frontend build the root path still answers plainly (no white screen)."""
    app = create_app(make_settings(tmp_path), spa_dir=tmp_path / "missing-dist")
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "Spyglass" in response.text


def test_root_serves_spa_index_when_build_exists(tmp_path: Path) -> None:
    """With a frontend build present, the root path serves its index.html."""
    spa = tmp_path / "dist"
    spa.mkdir()
    (spa / "index.html").write_text("<html><body>SPA build</body></html>", encoding="utf-8")
    app = create_app(make_settings(tmp_path), spa_dir=spa)
    with TestClient(app) as client:
        response = client.get("/")
    assert response.status_code == 200
    assert "SPA build" in response.text


def test_the_entry_page_is_checked_again_on_every_load(tmp_path: Path) -> None:
    """After an update a browser must not show the earlier interface from its own store."""
    spa = tmp_path / "dist"
    spa.mkdir()
    (spa / "index.html").write_text("<html><body>SPA build</body></html>", encoding="utf-8")
    app = create_app(make_settings(tmp_path), spa_dir=spa)
    with TestClient(app) as client:
        response = client.get("/")
    assert response.headers["cache-control"] == "no-cache"


def test_favicon_is_served_from_the_build(tmp_path: Path) -> None:
    """The browser tab's icon, copied into the build by Vite, is served at /favicon.svg."""
    spa = tmp_path / "dist"
    spa.mkdir()
    (spa / "index.html").write_text("<html></html>", encoding="utf-8")
    (spa / "favicon.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding="utf-8")
    app = create_app(make_settings(tmp_path), spa_dir=spa)
    with TestClient(app) as client:
        response = client.get("/favicon.svg")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("image/svg+xml")
    assert response.text.startswith("<svg")


def test_favicon_is_404_when_the_build_has_none(tmp_path: Path) -> None:
    """A build without the icon answers 404 at /favicon.svg, never an error page."""
    spa = tmp_path / "dist"
    spa.mkdir()
    (spa / "index.html").write_text("<html></html>", encoding="utf-8")
    app = create_app(make_settings(tmp_path), spa_dir=spa)
    with TestClient(app) as client:
        response = client.get("/favicon.svg")
    assert response.status_code == 404


def _no_background_embed(monkeypatch) -> None:
    """Neutralize the background embed job for backup tests.

    The embed job runs in a worker thread; if its DB connection outlives
    engine.dispose() at teardown it raises a late-GC ResourceWarning that the
    suite's `filterwarnings = error` turns into a failure. Backup tests do not
    care about embeddings, so we make the job a no-op to keep them deterministic.
    """
    monkeypatch.setattr("spyglass_service.app.embed_pending_all", lambda *args, **kwargs: None)


def test_lifespan_writes_a_database_backup(tmp_path: Path, monkeypatch) -> None:
    """Startup snapshots the freshly-initialized DB so a corrupt run is recoverable."""
    from spyglass_service.backup import list_backups

    _no_background_embed(monkeypatch)
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app):
        pass
    assert len(list_backups(settings.backups_dir)) == 1


def test_refresh_writes_an_additional_backup(tmp_path: Path, monkeypatch) -> None:
    """A successful refresh takes a fresh snapshot on top of the startup backup."""
    from spyglass_service.backup import list_backups

    _no_background_embed(monkeypatch)
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app) as client:
        client.post("/api/refresh")
    # Startup backup plus the post-refresh backup; same-second names stay distinct.
    assert len(list_backups(settings.backups_dir)) == 2


def test_refresh_then_embeddings_exist(tmp_path: Path) -> None:
    """After a refresh, the background job embeds carded items -- no Claude session involved."""
    import time

    from sqlmodel import Session, select

    from spyglass_service.models import Card, Embedding, Item

    app = create_app(make_settings(tmp_path))
    with TestClient(app) as client:
        engine = app.state.engine
        # Seed an item + card so there is something to embed.
        with Session(engine) as session:
            item = Item(
                source="rss",
                external_id="e1",
                title="Alpha",
                url="https://x.test",
                summary="s",
            )
            session.add(item)
            session.commit()
            session.refresh(item)
            session.add(Card(item_id=item.id, summary="s"))
            session.commit()
        client.post("/api/refresh")
        # The embed runs in a background thread; poll briefly for the row to appear.
        deadline = time.monotonic() + 5.0
        rows: list = []
        while time.monotonic() < deadline:
            with Session(engine) as session:
                rows = session.exec(select(Embedding)).all()
            if rows:
                break
            time.sleep(0.05)
    assert rows, "expected a background-embedded row after refresh"


def test_startup_backup_skipped_on_a_full_disk_is_logged_as_skipped(tmp_path: Path, monkeypatch) -> None:
    """A refused snapshot (too little free space) is a skipped run-log row, and startup goes on."""
    from sqlmodel import Session, select

    from spyglass_service import backup as backup_mod
    from spyglass_service.models import RunLog

    _no_background_embed(monkeypatch)
    settings = make_settings(tmp_path)
    settings.backups_dir.mkdir(parents=True, exist_ok=True)
    (settings.backups_dir / "spyglass-20260101-030000.db").write_bytes(b"x" * 100)
    monkeypatch.setattr(backup_mod, "_free_bytes", lambda _folder: 1)
    app = create_app(settings)
    with TestClient(app):
        pass
    with Session(app.state.engine) as session:
        rows = session.exec(select(RunLog).where(RunLog.source == "backup")).all()
    assert [r.status for r in rows] == ["skipped"]
    assert "disk" in (rows[0].detail or "").lower()


def test_startup_moves_files_you_sent_in_out_of_the_caches(tmp_path: Path, monkeypatch) -> None:
    """A picture sent in that is still in the image cache is safe in its own store after start-up."""
    from sqlmodel import Session

    from spyglass_service.db import create_db_engine, init_db
    from spyglass_service.models import Item
    from spyglass_service.radar import from_you_store, media_proxy
    from spyglass_service.radar.import_image import image_fields
    from spyglass_service.radar.models import ItemState, ReaderDoc

    _no_background_embed(monkeypatch)
    settings = make_settings(tmp_path)
    url = "https://team.slack.com/files/U1/F200/chart.png"
    png = b"\x89PNG\r\n\x1a\n" + b"\x00" * 50
    seed = create_db_engine(settings.db_path)
    init_db(seed)
    with Session(seed) as session:
        item = Item(source="capture", external_id=url, title="chart", url=url)
        session.add(item)
        session.commit()
        session.add(ReaderDoc(item_id=item.id, html=image_fields(url, "chart", None)["html"],
                              lead_image=url, source_url=url))
        session.add(ItemState(item_id=item.id, from_user=True, captured_via="slack"))
        session.commit()
        item_id = item.id
    seed.dispose()
    media_proxy.cache_put(settings.data_dir / "img_cache", url, png, "image/png")

    with TestClient(create_app(settings)):
        pass

    assert from_you_store.find(settings.data_dir, item_id)[0].read_bytes() == png


def test_the_browser_gate_is_open_while_the_service_runs_and_closed_after_it(tmp_path: Path) -> None:
    """Pages that wait for the reading browser give up at shutdown, also without a scheduler."""
    browser_gate.GATE.close()  # as a service that ran earlier in this process left it
    with TestClient(create_app(make_settings(tmp_path))):
        with browser_gate.GATE.hold():
            pass
    try:
        with browser_gate.GATE.hold():
            raise AssertionError("the gate let a page in after the service stopped")
    except browser_gate.GateStopped:
        pass
