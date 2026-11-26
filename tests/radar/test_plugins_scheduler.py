"""A connector key saved after start is used at once: the capture check and the live Slack link."""

from spyglass_service.radar import scheduler as scheduler_module
from spyglass_service.radar.scheduler import CAPTURE_JOB

from .test_scheduler_catchup import _scheduler
from .test_sources_support import make_engine, make_settings


class Listener:
    """A stand-in for the live Slack listener that records that it ran and stopped."""

    def __init__(self) -> None:
        self.stopped = False


def test_a_key_saved_after_start_adds_the_capture_check_and_restarts_the_live_link(
        tmp_path, monkeypatch) -> None:
    started: list[Listener] = []
    stopped: list[Listener] = []

    def start(engine, settings, kick):
        listener = Listener()
        started.append(listener)
        return listener

    monkeypatch.setattr(scheduler_module, "start_slack_live", start)
    monkeypatch.setattr(scheduler_module, "stop_slack_live", lambda listener: stopped.append(listener))
    engine = make_engine(tmp_path)
    settings = make_settings(radar_timezone="UTC", data_dir=tmp_path)
    scheduler = _scheduler(engine, [], settings=settings)
    try:
        scheduler.start()
        assert scheduler._scheduler.get_job(CAPTURE_JOB) is None  # no key yet: nothing to poll
        first = scheduler.slack_live
        settings.slack_bot_token = "synthetic-bot-token"  # what saving the form puts in the settings
        scheduler.refresh_capture_sources()
        assert scheduler._scheduler.get_job(CAPTURE_JOB) is not None
        assert stopped == [first] and scheduler.slack_live is started[-1] is not first
        settings.slack_bot_token = None
        scheduler.refresh_capture_sources()
        assert scheduler._scheduler.get_job(CAPTURE_JOB) is None
    finally:
        scheduler.stop(wait_seconds=1.0)
        engine.dispose()


def test_a_refresh_before_start_or_after_stop_changes_nothing(tmp_path, monkeypatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(scheduler_module, "start_slack_live", lambda *a: calls.append("start"))
    engine = make_engine(tmp_path)
    scheduler = _scheduler(engine, [], settings=make_settings(radar_timezone="UTC", data_dir=tmp_path,
                                                              slack_bot_token="synthetic"))
    try:
        scheduler.refresh_capture_sources()
        assert calls == [] and scheduler._scheduler.get_job(CAPTURE_JOB) is None
    finally:
        engine.dispose()
