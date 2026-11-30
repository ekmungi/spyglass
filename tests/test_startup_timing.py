"""Tests for the start-up timing lines: one line per step, written even when no logging is set up."""

import io
import logging
import sys

import pytest

from spyglass_service.startup_timing import (
    LOGGER_NAME,
    StartupTimer,
    seconds_since_process_start,
    timing_logger,
)


class FakeClock:
    """A clock the test moves by hand."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_step_records_its_seconds_and_writes_one_line(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    timer = StartupTimer(clock=clock)
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        with timer.step("damage check"):
            clock.now += 3.1
    assert timer.steps == (("damage check", pytest.approx(3.1)),)
    assert [r.getMessage() for r in caplog.records] == ["start-up: damage check took 3.10 s"]


def test_step_is_recorded_when_it_raises(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    timer = StartupTimer(clock=clock)
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        with pytest.raises(ValueError):
            with timer.step("safety copy"):
                clock.now += 1.0
                raise ValueError("disk full")
    assert timer.steps == (("safety copy", pytest.approx(1.0)),)
    assert "safety copy failed after 1.00 s" in caplog.records[0].getMessage()


def test_current_names_the_running_step() -> None:
    timer = StartupTimer(clock=FakeClock())
    assert timer.current is None
    with timer.step("table set-up"):
        assert timer.current == "table set-up"
    assert timer.current is None


def test_note_records_a_duration_measured_elsewhere(caplog: pytest.LogCaptureFixture) -> None:
    timer = StartupTimer(clock=FakeClock())
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        timer.note("loading the program code", 4.812)
    assert timer.steps == (("loading the program code", 4.812),)
    assert caplog.records[0].getMessage() == "start-up: loading the program code took 4.81 s"


def test_mark_reports_seconds_since_the_timer_began(caplog: pytest.LogCaptureFixture) -> None:
    clock = FakeClock()
    timer = StartupTimer(clock=clock)
    clock.now += 6.25
    with caplog.at_level(logging.INFO, logger=LOGGER_NAME):
        assert timer.mark("pages answered") == pytest.approx(6.25)
    assert caplog.records[0].getMessage() == "start-up: pages answered after 6.25 s"


def test_elapsed_counts_from_the_timer_start() -> None:
    clock = FakeClock()
    timer = StartupTimer(clock=clock)
    clock.now += 2.0
    assert timer.elapsed() == pytest.approx(2.0)


def test_lines_reach_the_error_output_when_no_logging_is_set_up(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The installed app has no log set-up: Python then drops information lines of every logger
    without an output of its own. The timing logger must write them anyway, to the error output
    as it is at that moment (the installed app points it at its log file after start)."""
    timing_logger()  # the output is attached before the error output is swapped, as in the app
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stderr", captured)
    StartupTimer(clock=FakeClock()).note("cards", 0.1)
    assert "start-up: cards took 0.10 s" in captured.getvalue()


def test_a_missing_error_output_is_survived(monkeypatch: pytest.MonkeyPatch) -> None:
    """A windowless program has no error output until its log files are opened."""
    monkeypatch.setattr(sys, "stderr", None)
    StartupTimer(clock=FakeClock()).note("cards", 0.1)  # must not raise


def test_timing_logger_attaches_its_output_once() -> None:
    first = timing_logger()
    second = timing_logger()
    assert first is second
    assert len(first.handlers) == 1
    assert first.level == logging.INFO


def test_seconds_since_process_start_is_a_plausible_age_or_unknown() -> None:
    age = seconds_since_process_start()
    assert age is None or 0.0 <= age < 24 * 3600
    if sys.platform == "win32":
        assert age is not None
