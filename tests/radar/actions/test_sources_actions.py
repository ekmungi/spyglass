"""The other Sources actions: the list, the built-in entries, sending in a link and the channel states."""

from datetime import UTC, datetime

from sqlmodel import Session, select

from spyglass_service.models import Feed, Item, RunLog
from spyglass_service.radar.actions import sources_actions
from spyglass_service.radar.actions.registry import ActionContext
from spyglass_service.radar.models import ActionLog

from .conftest import run


def _feeds(ctx) -> list[Feed]:
    """Every stored feed."""
    with Session(ctx.engine) as session:
        return list(session.exec(select(Feed)).all())


def test_the_list_shows_feeds_with_item_counts_and_what_can_still_be_added(source_ctx) -> None:
    with Session(source_ctx.engine) as session:
        session.add(Feed(feed_url="https://a.example.org/rss", name="A", kind="rss", added_via="manual"))
        session.add(Item(source="rss", external_id="1", title="t", url="https://a.example.org/1",
                         feed_url="https://a.example.org/rss"))
        session.add(Item(source="hn", external_id="h1", title="hn", url="https://news.example.org/h1"))
        session.commit()
    run(source_ctx, "sources_add_builtin", kind="hacker_news")
    got = run(source_ctx, "sources_list").result
    by_name = {f["name"]: f for f in got["feeds"]}
    assert by_name["A"]["item_count"] == 1 and by_name["A"]["built_in"] is False
    assert by_name["Hacker News"]["item_count"] == 1 and by_name["Hacker News"]["built_in"] is True
    assert got["can_add"] == [{"kind": "community_papers", "name": "Community papers (Hugging Face)"}]


def test_adding_a_built_in_source_twice_keeps_one(source_ctx) -> None:
    first = run(source_ctx, "sources_add_builtin", kind="community_papers")
    second = run(source_ctx, "sources_add_builtin", kind="community_papers")
    assert first.ok and first.result["added"] is True and first.result["label"] == "Added the source"
    assert second.ok and second.result["added"] is False
    assert len(_feeds(source_ctx)) == 1


def test_an_unknown_built_in_source_is_refused_with_the_names_that_exist(source_ctx) -> None:
    result = run(source_ctx, "sources_add_builtin", kind="fda")
    assert not result.ok and "hacker_news" in result.error
    assert not run(source_ctx, "sources_remove_builtin", kind="fda").ok
    assert _feeds(source_ctx) == []


def test_removing_a_built_in_source_keeps_the_items_it_brought(source_ctx) -> None:
    run(source_ctx, "sources_add_builtin", kind="hacker_news")
    with Session(source_ctx.engine) as session:
        session.add(Item(source="hn", external_id="h1", title="hn", url="https://news.example.org/h1"))
        session.commit()
    result = run(source_ctx, "sources_remove_builtin", kind="hacker_news")
    assert result.ok and result.result["detail"] == "Hacker News" and _feeds(source_ctx) == []
    with Session(source_ctx.engine) as session:
        assert len(session.exec(select(Item)).all()) == 1
    again = run(source_ctx, "sources_remove_builtin", kind="hacker_news")
    assert not again.ok and again.error == "That source is not in the list."


def test_sending_a_link_adds_it_and_asks_the_scheduler_to_judge_it(source_ctx, monkeypatch) -> None:
    calls = {}

    def fake_capture(engine, settings, url, note=None, via="manual"):
        calls.update(url=url, note=note, via=via)
        return 12

    class Scheduler:
        kicked = 0

        def kick_assessment(self) -> None:
            Scheduler.kicked += 1

    class State:
        radar_scheduler = Scheduler()

    monkeypatch.setattr(sources_actions, "capture_url", fake_capture)
    ctx = ActionContext(source_ctx.engine, source_ctx.settings, State())
    result = run(ctx, "sources_send_link", url="https://example.org/a", note="for Monday")
    assert result.ok and result.result["item_id"] == 12 and result.result["label"] == "Sent the link to From you"
    assert calls == {"url": "https://example.org/a", "note": "for Monday", "via": "manual"}
    assert Scheduler.kicked == 1


def test_a_link_to_a_private_address_is_refused_and_nothing_is_stored(source_ctx) -> None:
    for url in ("http://localhost:7777/x", "http://192.168.0.4/admin", "ftp://example.org/file"):
        result = run(source_ctx, "sources_send_link", url=url)
        assert not result.ok and result.error, url
    with Session(source_ctx.engine) as session:
        assert session.exec(select(Item)).all() == []


def _set(ctx, **values) -> None:
    """Put values on the settings object, as a saved connector does."""
    for name, value in values.items():
        setattr(ctx.settings, name, value)


def test_channels_that_are_not_set_up_say_what_is_missing_and_where_to_set_them_up(source_ctx) -> None:
    channels = {c["id"]: c for c in run(source_ctx, "sources_channel_state").result["channels"]}
    assert set(channels) == {"slack", "raindrop", "gmail"}
    assert channels["slack"]["state"] == "not set up"
    assert channels["slack"]["missing"] == ["the bot token", "the channel to read"]
    assert "Plugins and tools" in channels["gmail"]["set_up_in"]


def test_a_set_up_channel_is_working_or_failing_by_its_last_run_and_no_secret_is_shown(source_ctx) -> None:
    _set(source_ctx, slack_bot_token="xoxb-test-token-value", slack_capture_channel="C123",
         raindrop_token="rd-token-value")
    with Session(source_ctx.engine) as session:
        session.add(RunLog(source="radar:slack", status="ok", detail="2 new",
                           finished_at=datetime(2026, 11, 1, 8, 0, tzinfo=UTC)))
        session.add(RunLog(source="raindrop", status="ok", detail="1 new"))
        session.commit()
    first = run(source_ctx, "sources_channel_state")
    states = {c["id"]: c["state"] for c in first.result["channels"]}
    assert states == {"slack": "working", "raindrop": "working", "gmail": "not set up"}
    with Session(source_ctx.engine) as session:
        session.add(RunLog(source="radar:slack", status="error", detail="invalid_auth"))
        session.commit()
    second = run(source_ctx, "sources_channel_state")
    slack = next(c for c in second.result["channels"] if c["id"] == "slack")
    assert slack["state"] == "failing" and slack["detail"] == "invalid_auth"
    text = str(second.result) + str(first.result)
    assert "xoxb-test-token-value" not in text and "rd-token-value" not in text


def test_a_set_up_channel_that_never_ran_waits_for_its_first_check(source_ctx) -> None:
    _set(source_ctx, raindrop_token="rd-token-value")
    channels = {c["id"]: c for c in run(source_ctx, "sources_channel_state").result["channels"]}
    assert channels["raindrop"]["state"] == "waiting for its first check"


def test_writes_are_recorded_and_reads_are_not(source_ctx) -> None:
    run(source_ctx, "sources_list")
    run(source_ctx, "sources_channel_state")
    run(source_ctx, "sources_add_builtin", kind="hacker_news")
    with Session(source_ctx.engine) as session:
        assert [r.action for r in session.exec(select(ActionLog)).all()] == ["sources_add_builtin"]
