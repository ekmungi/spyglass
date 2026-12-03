"""FastAPI application factory: lifespan, health, refresh, activity, SPA serving."""

import asyncio
import logging
import threading
import webbrowser
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from spyglass_service import __version__, browser_gate, child_processes
from spyglass_service.api_briefs import router as briefs_router
from spyglass_service.api_cards import router as cards_router
from spyglass_service.api_content import router as content_router
from spyglass_service.api_feeds import router as feeds_router
from spyglass_service.api_inbox import router as inbox_router
from spyglass_service.api_jobs import router as jobs_router
from spyglass_service.api_link import router as link_router
from spyglass_service.api_pages import router as pages_router
from spyglass_service.api_settings import router as settings_router
from spyglass_service.api_taxonomy import router as taxonomy_router
from spyglass_service.backup import BackupSkipped, backup_db, start_copy_is_due
from spyglass_service.brief import compose_due_briefs
from spyglass_service.cards import materialize_cards
from spyglass_service.categories import migrate_categories_once, migrate_group_label_to_category
from spyglass_service.collectors.factory import build_collectors
from spyglass_service.config import OVERLAY_KEYS, Settings, apply_overlay
from spyglass_service.desktop.datadir import (
    ready_version,
    record_data_version,
    record_ready_version,
)
from spyglass_service.desktop.platform_base import DesktopPlatform
from spyglass_service.db import (
    backfill_rss_feed_urls,
    check_db_integrity,
    create_db_engine,
    ensure_wal,
    init_db,
)
from spyglass_service.documents import set_yt_transcribe_cmd
from spyglass_service.yt_discovery import discover_yt_transcribe
from spyglass_service.extension_copy import sync_extension_copy
from spyglass_service.radar import llm_chain
from spyglass_service.radar.import_key import button_key
from spyglass_service.radar.upgrade_070 import run_upgrade_070
from spyglass_service.capabilities import LocalModelMissing
from spyglass_service.embeddings import EmbeddingIndex, embed_pending_all
from spyglass_service.enrich import enrich_item, run_scheduled_enrich
from spyglass_service.claude_jobs import reset_interrupted as reset_interrupted_claude_jobs
from spyglass_service.fetch_worker import FetchWorker, JobRunner, reset_interrupted
from spyglass_service.job_worker import ClaudeJobWorker
from spyglass_service.claude_link import (
    DEFAULT_PROMPT,
    LinkOpener,
    card_titles,
    default_opener,
    name_cards,
    session_link,
)
from spyglass_service.mcp_register import ensure_mcp_registration
from spyglass_service.request_guards import (
    ALLOWED_ORIGIN,
    CrossSiteGuard,
    require_json,
)
from spyglass_service.mcp_server import ServiceState, build_mcp
from spyglass_service.skill_sync import default_repo_skills_dir, sync_skills
from spyglass_service.models import RunLog
from spyglass_service.rebucket import (
    _rebucket_marker_done,
    _set_rebucket_marker,
    rebucket_recent_briefs,
)
from spyglass_service.recategorize import is_recategorize_running, run_recategorize
from spyglass_service.refresh import is_stale, run_refresh
from spyglass_service.search_index import FAILED as SEARCH_CHANGE_FAILED
from spyglass_service.search_index import MIGRATED as SEARCH_CHANGED
from spyglass_service.search_index import compact_database, migrate_search_index
from spyglass_service.search_index import needs_change as search_needs_change
from spyglass_service.security_headers import SecurityHeaders
from spyglass_service.single_writer import SingleWriter
from spyglass_service.startup_gate import StartupGate, guard_writes, refused_write_response
from spyglass_service.startup_state import Phase, StartupState
from spyglass_service.startup_timing import StartupTimer


class SelectionPayload(BaseModel):
    """Dashboard multi-select body: which cards a Claude session should pick up.

    open_card_id, when sent, is the item open in the reader ("this one" in the linked session);
    an older dashboard that omits it leaves the open item as it was.
    """

    card_ids: list[int]
    open_card_id: int | None = None


class LaunchPayload(BaseModel):
    """Open-in-Claude body: optional prompt for the new Claude desktop session.

    model is accepted for older dashboards and ignored: a claude:// link has no model
    parameter, so the desktop app's own model picker applies.
    """

    prompt: str | None = None
    model: str | None = None
    # False for a job (Process inbox): the prompt does not name the cards ticked in the Workspace.
    include_selection: bool = True


# Shown at / when the frontend has not been built yet; never a white screen.
_PLACEHOLDER = (
    "<html><body><h1>Spyglass</h1>"
    "<p>The service is running, but no dashboard build was found.</p></body></html>"
)


logger = logging.getLogger(__name__)

# How long a stop waits for a start-up sequence that is still running in the background.
STARTUP_STOP_WAIT_S = 2.0

# The browser extension's source, two folders above the package (found the same way as the
# bundled skills and the built frontend).
_EXTENSION_SOURCE = Path(__file__).resolve().parents[2] / "browser-extension"


def create_app(
    settings: Settings,
    shutdown_handler: Callable[[], None] | None = None,
    spa_dir: Path | None = None,
    link_opener: LinkOpener | None = None,
    open_external: Callable[[str], None] | None = None,
    index: EmbeddingIndex | None = None,
    skip_startup_embed: bool = False,
    fetch_runner: JobRunner | None = None,
    skip_fetch_worker: bool = False,
    claude_worker: ClaudeJobWorker | None = None,
    skip_claude_worker: bool = False,
    radar: bool = False,
    started_by: str = "developer",
    desktop_platform: DesktopPlatform | None = None,
    background_startup: bool = False,
) -> FastAPI:
    """Build the Spyglass FastAPI app.

    settings: runtime configuration. shutdown_handler: called by POST /api/shutdown
    so the host process (the Obsidian plugin's child) can stop gracefully.
    spa_dir: directory holding the built frontend; a placeholder page is served
    when it does not exist.
    open_external: callable used by POST /api/cards/{id}/open-external to open the
    item url in the host browser. Defaults to webbrowser.open. Injected for testing
    so the real browser is never opened during the test suite.
    index: optional pre-built embedding index; if None, ServiceState builds one lazily
    on first call to ensure_index().
    skip_startup_embed: when True the lifespan does NOT fire _schedule_embed at startup.
    Use in tests that manually control the embed/categorize pass to prevent background
    threadpool races against test-seeded data.
    fetch_runner: what a queued full-text fetch actually does. Defaults to the
    enrichment cascade with the relevance gate bypassed; injected in tests so the queue can be
    exercised without the network or an LLM.
    skip_fetch_worker: when True the fetch worker thread is created but never started, so
    API tests can assert on queued state without a live worker racing them to completion.
    claude_worker: the background-job worker; built from the settings when None, so tests
    can inject one with a fake Claude run. skip_claude_worker: create it but never start it.
    started_by: who launched this process ("developer" for `python -m spyglass_service`,
    "desktop" for the tray launcher); /api/health reports it so a second launch can tell
    whether the service on the port is its own.
    desktop_platform: the operating-system adapter behind the Settings routes for "Start with
    Windows" and the extensions page; None means those routes report nothing available.
    background_startup: when True the port answers before the start-up steps have run, and the
    steps run afterwards in a worker thread (the real service). When False, the default, every
    step runs before the port answers, as the tests expect.
    """

    # What the editable settings are before the reader's saved choices are laid over them (the
    # environment and the defaults). "Reset everything" puts these back in the running service.
    settings_baseline = {key: getattr(settings, key) for key in OVERLAY_KEYS}
    # Dashboard-edited settings overlay the env config on every start.
    settings = apply_overlay(settings)
    # Resolve the yt-transcribe CLI once (explicit setting or auto-discovery) so video
    # full-text finds the binary even when ~/.local/bin is not on the service's PATH.
    set_yt_transcribe_cmd(settings.yt_transcribe_cmd or discover_yt_transcribe(settings.vault_path))
    # Engine and shared state are created eagerly so the MCP server can bind to
    # them at construction time; the schema is created during startup.
    # Where this start stands; the requests and the database connections read it.
    gate = StartupState()
    # A connection leaves the file as it is while the file may not be written (see the engine).
    engine = create_db_engine(settings.db_path, may_set_journal=lambda: not gate.read_only)
    state = ServiceState(settings=settings, engine=engine, index=index)
    guard_writes(engine, gate)
    # Measures the start-up steps and writes one log line for each.
    timer = StartupTimer()
    gate.step_provider = lambda: timer.current
    # The background start-up sequence, held so it is not collected while it runs.
    _startup_tasks: set[asyncio.Task] = set()
    # Set by a stop, so a sequence that is still running starts nothing more.
    _stop_startup = threading.Event()
    mcp_app = build_mcp(state).http_app(path="/")

    def _default_fetch_runner(card_id: int) -> None:
        """Run the enrichment cascade for one queued card, bypassing the relevance gate.

        A queued job only ever exists because the user explicitly asked for this card's
        full text, so the Gate-1 cutoff is bypassed exactly as the old synchronous
        endpoint did.
        """
        enrich_item(engine, state.ensure_index(), settings, card_id, bypass_gate=True)

    # One serial background worker drains on-demand fetches, so a
    # fetch's progress lives in the DB instead of in the reader pane's React state --
    # which the dashboard destroys the moment another card is opened.
    fetch_worker = FetchWorker(engine, fetch_runner or _default_fetch_runner)
    # Hidden Claude runs for Prepare detail and File it. It opens Obsidian through the
    # same opener as the dashboard's links, looked up at call time so tests can swap it.
    job_worker = claude_worker or ClaudeJobWorker(
        engine, settings, opener=lambda url: app.state.link_opener(url))

    # Background shallow embedding. Held in a set so the task is not GC'd before it runs.
    _embed_tasks: set[asyncio.Task] = set()
    # Serialize the Daily Brief compose so two overlapping passes (startup +
    # an on-open refresh, or two rapid refreshes) can never both compose the same un-briefed
    # day. compose_due_briefs is idempotent by day, but between reading eligibility and
    # stamping, a concurrent pass could pick the same day -- the gate makes the second a skip.
    _compose_gate = SingleWriter()

    # True when this process runs the redesigned pipeline (the real service entry point).
    # Tests that build the app directly keep the older behaviour unless they ask for radar.
    radar_owns_pipeline = radar and settings.radar_replaces_legacy

    def _compose_due_briefs_guarded() -> None:
        """Compose every due publish-day brief, at most one pass at a time.

        compose_due_briefs self-limits to un-briefed days (a repeated pass is a no-op, no
        LLM call, once caught up) and pauses per bucket internally -- an LLM failure on one
        day is logged and skipped there, never raised. The single-writer gate additionally
        stops an overlapping refresh/startup pass from double-composing a day."""
        _compose_gate.run(lambda: compose_due_briefs(engine, state.ensure_index(), settings))

    def _schedule_embed(force_enrich: bool = False) -> None:
        """Embed pending items, then run the enrichment pass, off the event loop.

        force_enrich=True (the refresh path, when new items arrived) bypasses the daily
        guard so freshly-collected cards are judged promptly."""
        def _work() -> None:
            embed_pending_all(engine, state.ensure_index())  # keeps blurb coverage
            if radar_owns_pipeline:
                # The radar scheduler judges items and composes the brief; running the older
                # enrichment and composer as well would pay for every item twice.
                return
            # Enrichment cascade: guarded to <= once/day at startup, forced on a
            # refresh that brought in new items. No Claude session.
            run_scheduled_enrich(engine, state.ensure_index(), settings, force=force_enrich)
            # Daily Brief: compose every due publish-day brief AFTER
            # enrichment so freshly-judged cards make the same day's brief (guarded).
            _compose_due_briefs_guarded()

        task = asyncio.create_task(run_in_threadpool(_work))
        _embed_tasks.add(task)
        task.add_done_callback(_embed_tasks.discard)

    def _schedule_compose() -> None:
        """Run a guarded compose pass off the event loop, without the embed/enrich work.

        On-open trigger: fired when a refresh skips collection because data is
        still fresh -- a local publish-day may have closed since the last pass, so compose
        any newly-due day now rather than waiting for a restart or the next stale refresh.
        Idempotent + single-writer gated: a no-op (no LLM) when nothing is due, a skip when
        a compose is already running."""
        if radar_owns_pipeline:
            return
        task = asyncio.create_task(run_in_threadpool(_compose_due_briefs_guarded))
        _embed_tasks.add(task)
        task.add_done_callback(_embed_tasks.discard)

    # Background Recategorize pass. Held in a set so the task is not GC'd mid-run.
    _recat_tasks: set[asyncio.Task] = set()

    def _kick_recategorize() -> None:
        """Run the Recategorize pass off the event loop (fire-and-forget, like _schedule_embed).

        run_recategorize writes its own RunLog('recategorize') -- 'running' at the start and the
        JSON result at the end -- which the Settings UI polls via GET /api/recategorize. It never
        raises, so a naming-LLM failure cannot take down the background task."""
        def _work() -> None:
            run_recategorize(engine, state.ensure_index(), settings)

        task = asyncio.create_task(run_in_threadpool(_work))
        _recat_tasks.add(task)
        task.add_done_callback(_recat_tasks.discard)

    def _backup_now() -> bool:
        """Snapshot the DB into the rotating backups dir; never breaks the caller.

        Returns True when a snapshot was written. A backup failure is recorded as a RunLog
        row -- visible in the Activity feed -- instead of raised, so a bad backup can never
        take down startup or a refresh. The DB has no other safety net (see the corruption
        incident).
        """
        try:
            return backup_db(
                settings.db_path,
                backups_dir=settings.backups_dir,
                keep=settings.backup_keep,
            ) is not None
        except Exception as exc:  # a skipped snapshot (BackupSkipped) is logged, not an error
            skipped = isinstance(exc, BackupSkipped)
            with Session(engine) as session:
                session.add(
                    RunLog(
                        source="backup",
                        status="skipped" if skipped else "error",
                        detail=str(exc),
                        finished_at=datetime.now(UTC),
                    )
                )
                session.commit()
            return False

    async def _run_backup() -> None:
        """Take a snapshot off the event loop (the blocking VACUUM INTO runs in the threadpool)."""
        await run_in_threadpool(_backup_now)

    def _keep_sent_files() -> None:
        """Move the reader's own pictures and PDFs out of the caches into their store; never raises."""
        from spyglass_service.radar import from_you_store  # noqa: PLC0415

        try:
            moved = from_you_store.move_from_caches(engine, settings.data_dir)
        except Exception:  # noqa: BLE001 -- start-up goes on; the weekly upkeep tries again
            logger.exception("could not move the files you sent in out of the caches")
            return
        if moved["images"] or moved["pdfs"]:
            logger.info("Moved files you sent in to their own store: %s", moved)

    def _start_radar_scheduler() -> object | None:
        """Start the radar scheduler (collect, assess, compose); None when it cannot start.

        A failure here is logged and never stops the service: the dashboard still opens and
        a collection can be started by hand."""
        try:
            from spyglass_service.radar.scheduler import RadarScheduler

            scheduler = RadarScheduler(engine, settings, state.ensure_index)
            scheduler.start()
            return scheduler
        except Exception:
            logger.exception("The radar scheduler could not start")
            return None

    def _is_first_start() -> bool:
        """True when this version has not yet run every start-up step on this data folder.

        Read from the folder's marker file and from the presence of the database file, never from
        inside the database, which has not been checked for damage at this point.
        """
        database = settings.db_path
        if not database.exists() or database.stat().st_size == 0:
            return True  # nothing to read yet, whatever the folder's note says
        return ready_version(settings.data_dir) != __version__

    def _on_loop(loop: asyncio.AbstractEventLoop, call: Callable[[], None]) -> None:
        """Run `call` on the event loop's own thread, where alone an asyncio task can be made."""
        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            call()
        else:
            loop.call_soon_threadsafe(call)

    def _startup(first_start: bool, loop: asyncio.AbstractEventLoop) -> None:
        """Run the start-up steps in order, each timed. Blocking; never needs the event loop.

        first_start: this version has not completed a start on this folder before. It runs on
        the event loop's thread when the steps come before the port opens, and in a worker
        thread when they come after it (`background_startup`).
        """
        # Surface a corrupt DB via /api/health instead of crash-looping: check
        # integrity BEFORE init_db (init_db itself raises on a malformed file), and skip every
        # DB-dependent startup step when it fails.
        with timer.step("checking the database"):
            db_ok = check_db_integrity(engine)
        app.state.db_ok = db_ok
        if not db_ok:
            gate.phase = Phase.DAMAGED
            logger.warning(
                "DB integrity check failed for %s; serving in degraded mode -- restore from a "
                "backup in %s (a backup is stored compressed: unpack the newest .db.gz file "
                "there and put it in the database's place)",
                settings.db_path,
                settings.backups_dir,
            )
            return
        if gate.read_only:
            # A normal start showed its pages before this point; from here they may also write.
            gate.allow_writes()
            timer.mark("writes allowed")
        # Connections opened before this point left the file's journal as it was.
        ensure_wal(engine)
        with timer.step("setting up the tables"):
            init_db(engine)
            # Note this version in the data folder so an older Spyglass refuses the folder later.
            record_data_version(settings.data_dir, __version__)
        # Keep this install's copy of the browser extension, with its address and key, so
        # the extension can adopt the key itself. Non-fatal: a failed copy must not stop the
        # service from starting.
        with timer.step("keeping the browser extension's copy"):
            try:
                sync_extension_copy(
                    _EXTENSION_SOURCE,
                    settings.data_dir,
                    f"http://127.0.0.1:{settings.port}",
                    button_key(settings.data_dir),
                )
            except OSError:
                logger.warning("could not keep the browser extension's copy", exc_info=True)
        # One-time migration: reset any RECENT pre-publish-day-windowing
        # briefs (un-stamp their cards + delete the rows) so the compose trigger
        # below rebuilds them into proper per-day briefs. Guarded to run exactly
        # once, ever -- must happen before _schedule_embed's compose_due_briefs
        # call on THIS startup, or the reset cards would sit unbriefed until the
        # next pass instead of being immediately re-bucketed.
        if not _rebucket_marker_done(engine):
            rebucket_recent_briefs(engine)
            _set_rebucket_marker(engine)
        if _stop_startup.is_set():
            return
        # Snapshot the just-initialized DB before anything mutates it this run. A first start
        # always does, because its upgrade steps change the data; a normal start changes
        # nothing by itself, so it writes a snapshot only when the newest one is old.
        copied = False
        if first_start or start_copy_is_due(settings.backups_dir):
            with timer.step("writing a safety copy"):
                copied = _backup_now()
        # One-time: a search index that still keeps its own copy of every article text is
        # rebuilt to read the text from where it is stored anyway. Never without a safety copy
        # written in this very start, which therefore holds the database as it was: when none
        # was due, one is written now, and when none can be written the change waits for the
        # next start. Afterwards the freed space goes back to the disk.
        search_change = None
        if search_needs_change(engine):
            if not copied:
                with timer.step("writing a safety copy"):
                    copied = _backup_now()
            if copied:
                with timer.step("storing each article text once"):
                    search_change = migrate_search_index(engine)
            else:
                logger.warning("The search index was not changed to store each text once, because "
                               "no safety copy could be written first; the next start tries again")
                search_change = SEARCH_CHANGE_FAILED
        if search_change == SEARCH_CHANGED:
            with timer.step("giving free space back to the disk"):
                compact_database(settings.db_path)
        # One-time: an existing folder keeps what the built-in searches used to give it (the
        # old profile when none is stored, the two sources, a subject for each topic). It
        # runs before the scheduler starts, and it is one transaction, so a failure leaves
        # the folder as it was and is tried again at the next start.
        if radar:
            with timer.step("updating your data for this version"):
                try:
                    run_upgrade_070(engine, settings)
                except Exception:  # noqa: BLE001 -- the service must still start
                    logger.exception("The upgrade step for this data folder failed; it will run again")
        # Pictures and PDFs the reader sent in that are still in a trimmed cache move to their
        # own store before any fetch can push them out. Repeating it is harmless.
        with timer.step("keeping the files you sent in"):
            _keep_sent_files()
        # Backfill Item.feed_url for RSS items collected before 0.13.0.
        # reader.db holds the authoritative entry→feed mapping; this is a no-op on
        # a fresh install or when reader.db does not yet exist.
        with timer.step("repairing feed addresses"):
            backfill_rss_feed_urls(engine, settings.data_dir / "reader.db")
        with timer.step("preparing the cards"):
            # Backfill cards for any items collected before the card model existed,
            # so an upgraded DB shows its items immediately.
            materialize_cards(engine)
            # One-time unify: existing group_label clusters become categories.
            migrate_group_label_to_category(engine)
            # One-time: seed the user-owned category set and fold drifted labels onto it.
            # Guarded (runs once) so it never re-seeds a bucket the user later removes in Settings.
            migrated = migrate_categories_once(engine)
            if migrated:
                logger.info("Category consolidation applied: %s", migrated)
        if _stop_startup.is_set():
            return
        if not skip_startup_embed:
            _on_loop(loop, _schedule_embed)
        with timer.step("starting the background work"):
            # A job left `running` means the service died mid-fetch. Fail it
            # before the worker starts, so it is visible rather than stuck forever.
            reset_interrupted(engine)
            # A Claude job left running died with the previous service; fail it.
            reset_interrupted_claude_jobs(engine)
            if not skip_claude_worker:
                job_worker.start()
            if not skip_fetch_worker:
                fetch_worker.start()
            if radar and settings.radar_scheduler:
                app.state.radar_scheduler = _start_radar_scheduler()
        # From now on a start of this version on this folder is a normal start. Not when the
        # change of the search index failed: the next start then tries it again as a first
        # start, behind the starting page and after a safety copy.
        if search_change != SEARCH_CHANGE_FAILED:
            record_ready_version(settings.data_dir, __version__)
        gate.phase = Phase.READY
        timer.mark("first start ready" if first_start else "ready")
        # The stored vectors are loaded by whoever needs them first. Asking here, after the
        # pages answer, means that is normally this step and not a reader's request. The start
        # is over at this point, so a failure here is logged and never undoes it.
        try:
            with timer.step("loading the search vectors"):
                state.ensure_index()
        except Exception:  # noqa: BLE001 -- the service is ready; the next use tries again
            logger.exception("The search vectors could not be prepared at the start")

    def _startup_in_background(first_start: bool, loop: asyncio.AbstractEventLoop) -> None:
        """The start-up steps for a port that already answers: a failure is shown, not raised.

        With the steps before the port, a failure stops the service from starting at all. Here
        the port is open, so the failure is logged and the starting page says where to read it.
        """
        try:
            _startup(first_start, loop)
        except Exception:
            logger.exception("Spyglass could not finish starting")
            gate.phase = Phase.FAILED

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # A service that ran earlier in this process closed the gate when it stopped. Opened
        # here, before anything else starts, so it can never follow this service's own close.
        browser_gate.GATE.reopen()
        # A service starting in this process accepts child processes again (a stop closes it).
        child_processes.reopen()
        loop = asyncio.get_running_loop()
        first_start = _is_first_start()
        if background_startup:
            # The port opens first. A first start shows only the starting page until every step
            # is done; a normal start shows its pages at once and lets nothing write until the
            # damage check has passed.
            gate.begin(Phase.STARTING if first_start else Phase.CHECKING)
            task = asyncio.create_task(
                run_in_threadpool(_startup_in_background, first_start, loop))
            _startup_tasks.add(task)
            task.add_done_callback(_startup_tasks.discard)
        else:
            _startup(first_start, loop)
        # Mirror the repo's bundled skills into the vault's .claude/skills so a
        # dashboard-launched session always loads the current instructions.
        # Independent of the DB; non-fatal (sync_skills swallows per-skill IO errors).
        if settings.vault_path:
            synced = sync_skills(default_repo_skills_dir(), settings.vault_path)
            if synced:
                logger.info("Synced bundled skills into the vault: %s", ", ".join(synced))
            # A Claude desktop session opened in the vault finds Spyglass through the vault's
            # .mcp.json; keep its spyglass entry present. Non-fatal.
            if settings.register_mcp and ensure_mcp_registration(settings.vault_path, settings.port):
                logger.info("Registered the spyglass MCP server in the vault's .mcp.json")
        # The mounted MCP app needs its own lifespan run inside ours.
        async with mcp_app.lifespan(app):
            timer.mark("the service can answer")
            yield
        # A start-up sequence that is still running starts nothing more, and gets a moment to
        # finish its present step before the workers and the database are closed under it.
        _stop_startup.set()
        if _startup_tasks:
            await asyncio.wait(list(_startup_tasks), timeout=STARTUP_STOP_WAIT_S)
        # Claude processes outside the job worker (a judging call in a collection, a streaming
        # reply) are told to end first: their threads are abandoned at a stop, and on Windows the
        # hard exit that ends the desktop app does not end child processes. The kills run while
        # the workers stop, and one registered after this is ended at once.
        kills = child_processes.start_kill_all()
        # Stop the workers before disposing the engine -- they hold sessions against it. The
        # whole stop must fit in eight seconds: the server 3 s, then the job worker 2 s (a Claude
        # run is the slowest thing to end, so it goes first), the scheduler 2 s and the fetch
        # worker 1 s. The kills' join below waits only for what is left of their 1 s cap counted
        # from their start, so the worst case stays 3 + 2 + 2 + 1 = 8 seconds.
        # Pages that wait for the reading browser give up now, whichever worker asked for them.
        browser_gate.GATE.close()
        job_worker.stop(timeout=2.0)
        radar_scheduler = getattr(app.state, "radar_scheduler", None)
        if radar_scheduler is not None:
            radar_scheduler.stop(wait_seconds=2.0)
        fetch_worker.stop(timeout=1.0)
        kills.join()
        engine.dispose()

    # No automatic documentation pages and no address list: the pages load their scripts from an
    # outside network, and such a script would count as the Spyglass page itself.
    app = FastAPI(title="Spyglass", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    # Which other page may read a reply: only the Obsidian app's own page address. The Spyglass
    # page reads its own service without asking, and a page on another port of this computer is
    # not the Spyglass page, so it is told nothing (no credentials, localhost-only tool).
    # Added first, so innermost: a request that the guards below let through is answered here
    # while the service is still starting, with the reply headers of every other answer.
    app.add_middleware(StartupGate, state=gate)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[ALLOWED_ORIGIN],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # CORS only stops another page from reading a reply; this stops its POST from running at
    # all. Added after CORS, so it runs before CORS sees the request.
    app.add_middleware(CrossSiteGuard)
    # A page that points its own domain at 127.0.0.1 could otherwise read every reply; its requests
    # still carry that domain in the Host header. Added after the guard above, so it runs first.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    # Added last, so outermost: security headers go on every response, refusals included.
    app.add_middleware(SecurityHeaders)
    # The local AI model is an optional part of the install: a request whose work needs it
    # answers 503 with the sentence that says how to add it, instead of a server error.
    @app.exception_handler(LocalModelMissing)
    async def local_model_missing(_request, exc: LocalModelMissing) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    # A read address that tried to write while the database was still being checked: the same
    # plain notice as a refused request. Any other database failure goes on as before.
    @app.exception_handler(OperationalError)
    async def refused_write(_request, exc: OperationalError) -> JSONResponse:
        notice = refused_write_response(gate, exc)
        if notice is None:
            raise exc
        return notice

    app.state.settings = settings
    app.state.settings_baseline = settings_baseline
    app.state.startup = gate
    app.state.startup_timer = timer
    # The judging reads the switches of the AI engines page from the database.
    llm_chain.bind_switch_store(settings, engine)
    # The first-start page stops this process after starting Spyglass again on another folder.
    app.state.shutdown_handler = shutdown_handler
    app.state.radar_scheduler = None
    app.state.started_by = started_by
    app.state.desktop_platform = desktop_platform
    app.state.engine = engine
    app.state.service_state = state
    state.app_state = app.state  # the tool server's actions read the scheduler from it
    # The manual /briefs/generate endpoint (a separate router) composes
    # through this same gate (exclusive/blocking) so it can't race a background compose
    # into a double-composed day.
    app.state.compose_gate = _compose_gate
    # The content router wakes this after enqueuing so a click is picked up
    # immediately rather than at the next poll.
    app.state.fetch_worker = fetch_worker
    app.state.claude_worker = job_worker
    app.state.open_external = open_external or webbrowser.open
    # Hands claude:// and obsidian:// links to the operating system; injectable for tests.
    app.state.link_opener = link_opener or default_opener
    app.mount("/mcp", mcp_app)
    app.include_router(briefs_router)
    app.include_router(cards_router)
    app.include_router(content_router)
    app.include_router(feeds_router)
    app.include_router(inbox_router)
    app.include_router(link_router)
    app.include_router(jobs_router)
    app.include_router(pages_router)
    app.include_router(settings_router)
    app.include_router(taxonomy_router)
    # The redesigned product layer; each feature module mounts itself under /api/radar.
    from spyglass_service.radar.api import build_router as build_radar_router

    app.include_router(build_radar_router())

    @app.get("/api/health")
    def health() -> dict[str, object]:
        """Liveness probe polled by the desktop app, the starting page and the Obsidian plugin.

        Reports degraded (still HTTP 200) when the DB failed its startup integrity check, so the
        plugin/dashboard can show the problem rather than the service crash-looping. While the
        service is still starting, the reply also names the phase, the step that is running and
        the seconds so far; a service that is ready answers exactly as it always has.
        """
        db_ok = getattr(app.state, "db_ok", True)
        reply: dict[str, object] = {
            "status": "ok" if db_ok else "degraded",
            "version": __version__,
            "db": "ok" if db_ok else "unhealthy",
            "started_by": started_by,
        }
        phase = gate.phase
        if phase in (Phase.STARTING, Phase.CHECKING, Phase.FAILED):
            reply["phase"] = phase.value
            reply["db"] = "unchecked" if not hasattr(app.state, "db_ok") else reply["db"]
            reply["step"] = gate.step() or ""
            reply["elapsed"] = round(gate.elapsed(), 1)
            if phase is not Phase.CHECKING:
                reply["status"] = phase.value
        return reply

    @app.post("/api/shutdown", status_code=202)
    def shutdown() -> dict[str, str]:
        """Request a graceful stop of the host process."""
        if shutdown_handler is not None:
            shutdown_handler()
        return {"status": "stopping"}

    @app.post("/api/refresh")
    async def refresh(if_stale: bool = False) -> dict:
        """Run all configured collectors; with if_stale, only when data is old.

        Collection is blocking I/O, so it runs in the threadpool. A summary row
        is always logged so staleness has a reference point even with 0 sources.

        Refused with 409 when the DB failed its integrity check: writing,
        embedding, or VACUUM-INTO-backing a malformed DB would make things worse. The
        plugin's auto-refresh treats a non-200 here as a failure and backs off.
        """
        if not getattr(app.state, "db_ok", True):
            raise HTTPException(status_code=409, detail="database degraded; restore from a backup")
        engine = app.state.engine
        max_age = timedelta(hours=settings.stale_hours)
        if if_stale and not is_stale(engine, max_age):
            # Data is still fresh so collection is skipped, but a local publish-day may have
            # closed since the last pass -- compose any newly-due brief now so
            # opening the app fills it without a restart. Idempotent + single-writer gated.
            _schedule_compose()
            return {"refreshed": False, "sources": 0}
        collectors = build_collectors(settings, engine)
        if radar_owns_pipeline:
            # The radar's own collection path: a newly added feed's archive is cut to recent
            # items and switched-off feeds add nothing. The plain collectors would store a whole
            # archive as new, and the pipeline would then pay to judge all of it.
            from spyglass_service.radar.sources import legacy

            new_count = await run_in_threadpool(legacy.run_legacy_collection, engine, settings)
            radar_scheduler = getattr(app.state, "radar_scheduler", None)
            if new_count and radar_scheduler is not None:
                radar_scheduler.kick_assessment()  # judge the new items now, not next cycle
        else:
            new_count = await run_in_threadpool(run_refresh, engine, collectors)
        with Session(engine) as session:
            session.add(
                RunLog(
                    source="refresh",
                    status="ok",
                    detail=f"{len(collectors)} sources",
                    finished_at=datetime.now(UTC),
                )
            )
            session.commit()
        # Judge freshly-collected items now (force past the daily guard) so they
        # don't sit unjudged until the next restart -- but only when new items arrived.
        _schedule_embed(force_enrich=new_count > 0)
        await _run_backup()  # Snapshot the DB now that a refresh has changed it.
        return {"refreshed": True, "sources": len(collectors)}

    @app.post("/api/recategorize", status_code=202)
    async def recategorize() -> dict:
        """Kick the background Recategorize pass: re-assign the Unsorted pile to
        the current categories, then cluster the remainder into candidate new categories.

        Fire-and-forget on the threadpool so the request returns immediately; the Settings UI
        polls GET /api/recategorize for progress + candidates. Refused with 409 on a degraded DB
        (never write to a malformed DB), and guarded so a second click while a run is
        already in flight is a no-op rather than a duplicate pass.
        """
        if not getattr(app.state, "db_ok", True):
            raise HTTPException(status_code=409, detail="database degraded; restore from a backup")
        if is_recategorize_running(engine):
            return {"status": "already_running"}
        _kick_recategorize()
        return {"status": "started"}

    @app.post("/api/selection", dependencies=[Depends(require_json)])
    def set_selection(payload: SelectionPayload) -> dict:
        """Record the dashboard's multi-select for pickup by a Claude session."""
        state.set_selection(payload.card_ids)
        if "open_card_id" in payload.model_fields_set:
            state.open_card_id = payload.open_card_id
        return {"card_ids": state.selection, "open_card_id": state.open_card_id}

    @app.post("/api/open-claude", response_model=None, dependencies=[Depends(require_json)])
    def open_claude(payload: LaunchPayload) -> dict | JSONResponse:
        """Open a new Claude desktop session (Code tab) in the vault, prompt typed in.

        The selected cards are named in the prompt; a prompt too long for a link becomes a
        hand-off the session fetches with get_handoff. 502 with the full prompt when the
        desktop app cannot be opened, so the dashboard can offer to copy it instead.
        """
        if settings.vault_path is None:
            raise HTTPException(status_code=409, detail="vault_path is not configured")
        cards = card_titles(engine, state.selection) if payload.include_selection else []
        prompt = name_cards(payload.prompt or DEFAULT_PROMPT, cards)
        url = session_link(prompt, settings.vault_path, state.handoffs)
        try:
            app.state.link_opener(url)
        except Exception:  # noqa: BLE001 -- any failure to open means "not available"
            logger.warning("Could not open the Claude desktop app", exc_info=True)
            return JSONResponse(
                status_code=502, content={"error": "claude_desktop_unavailable", "prompt": prompt}
            )
        return {"opened": True}

    @app.get("/api/selection")
    def get_selection() -> dict:
        """Current selection; empty before the user selects anything."""
        updated = state.selection_updated_at
        return {
            "card_ids": state.selection,
            "open_card_id": state.open_card_id,
            "updated_at": updated.isoformat() if updated else None,
        }

    @app.get("/api/runs")
    def runs(limit: int = 100) -> list[dict]:
        """Activity feed: latest runs first, for the dashboard's Activity tab."""
        if not getattr(app.state, "db_ok", True):
            raise HTTPException(status_code=409, detail="database degraded; restore from a backup")
        with Session(app.state.engine) as session:
            rows = session.exec(
                select(RunLog)
                .order_by(RunLog.started_at.desc())  # type: ignore[attr-defined]
                .limit(limit)
            ).all()
        return [row.model_dump(mode="json") for row in rows]

    index_file = spa_dir / "index.html" if spa_dir is not None else None
    if index_file is not None and index_file.is_file():
        assets_dir = spa_dir / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

        @app.get("/")
        def spa_index() -> FileResponse:
            """Serve the built dashboard's entry point.

            The page names the files of the current build, so a browser must ask for it again on every
            load ("no-cache" still lets it reuse its copy when the page has not changed). Without this,
            a browser can show the earlier interface for a while after an update.
            """
            return FileResponse(index_file, headers={"Cache-Control": "no-cache"})

        favicon_file = spa_dir / "favicon.svg"

        @app.get("/favicon.svg")
        def favicon() -> FileResponse:
            """Serve the browser tab's icon, which Vite copies from frontend/public into the build."""
            if not favicon_file.is_file():
                raise HTTPException(status_code=404, detail="this build has no favicon")
            return FileResponse(favicon_file, media_type="image/svg+xml")

    else:

        @app.get("/")
        def placeholder() -> HTMLResponse:
            """Plain informational page until the frontend build exists."""
            return HTMLResponse(_PLACEHOLDER)

    return app
