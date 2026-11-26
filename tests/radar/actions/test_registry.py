"""The action registry: lookup, the allowed set, checked inputs, failure handling and the record of writes."""

import json

import pytest
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from spyglass_service.radar.actions import registry
from spyglass_service.radar.actions.registry import (
    Action,
    ActionContext,
    ActionError,
    ActionRefused,
    describe,
    run_action,
)
from spyglass_service.radar.models import ActionLog, RadarDoc, dumps

from ..test_assist_support import make_settings


class _In(BaseModel):
    """Inputs of the test action."""

    text: str = Field(min_length=1, max_length=10)
    api_token: str = ""


def _write(ctx: ActionContext, args: _In) -> dict:
    """Store a document, then do what the text asks."""
    with Session(ctx.engine) as session:
        session.add(RadarDoc(key="probe", body=dumps({"t": args.text})))
        if args.text == "boom":
            raise RuntimeError("secret detail that must not reach the caller")
        if args.text == "plain":
            raise ActionError("That cannot be done because of a plain reason.")
        if args.text == "no":
            raise ActionRefused("This is done by hand in Settings.")
        session.commit()
    return {"stored": args.text}


def _read(ctx: ActionContext, args: _In) -> dict:
    """Return the text."""
    return {"text": args.text}


@pytest.fixture
def reg(monkeypatch: pytest.MonkeyPatch) -> None:
    """An empty registry holding one write action and one read action."""
    monkeypatch.setattr(registry, "_ACTIONS", {})
    registry.register(Action("test_write", "test", "Writes a probe.", _In, True, _write))
    registry.register(Action("test_read", "test", "Reads a probe.", _In, False, _read))


@pytest.fixture
def ctx(engine, tmp_path) -> ActionContext:
    """A context over a bare database."""
    return ActionContext(engine, make_settings(tmp_path), None)


def _log(engine) -> list[ActionLog]:
    """Every row of the record of writes."""
    with Session(engine) as session:
        return list(session.exec(select(ActionLog).order_by(ActionLog.id)).all())


def _probe(engine) -> RadarDoc | None:
    """The document the write action stores."""
    with Session(engine) as session:
        return session.get(RadarDoc, "probe")


def test_an_unknown_name_gives_a_plain_error(reg, ctx) -> None:
    result = run_action(ctx, "nope", {}, actor="t")
    assert not result.ok and not result.refused and result.result is None
    assert "nope" in result.error and result.error.endswith(".")


def test_a_name_outside_the_allowed_set_is_refused_and_runs_nothing(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": "hi"}, actor="t", allowed=frozenset({"test_read"}))
    assert not result.ok and result.refused and result.error
    assert _probe(ctx.engine) is None
    assert _log(ctx.engine) == []


def test_an_empty_allowed_set_allows_nothing_and_none_allows_everything(reg, ctx) -> None:
    assert run_action(ctx, "test_read", {"text": "a"}, actor="t", allowed=frozenset()).refused
    assert run_action(ctx, "test_read", {"text": "a"}, actor="t", allowed=None).ok


def test_inputs_that_fail_the_model_change_nothing(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": ""}, actor="t")
    assert not result.ok and not result.refused
    assert "text" in result.error
    assert _probe(ctx.engine) is None


def test_an_exception_inside_an_action_is_caught_rolled_back_and_not_leaked(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": "boom"}, actor="t")
    assert not result.ok and not result.refused
    assert "secret detail" not in result.error
    assert _probe(ctx.engine) is None
    assert _log(ctx.engine)[0].outcome.startswith("failed")


def test_a_plain_action_error_is_the_error_text(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": "plain"}, actor="t")
    assert result.error == "That cannot be done because of a plain reason."
    assert not result.refused and _probe(ctx.engine) is None


def test_an_action_that_refuses_gives_refused_true(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": "no"}, actor="t")
    assert result.refused and result.error == "This is done by hand in Settings."


def test_a_write_adds_one_row_with_time_actor_name_inputs_and_outcome(reg, ctx) -> None:
    result = run_action(ctx, "test_write", {"text": "hi", "api_token": "sk-123456"}, actor="profile agent")
    assert result.ok and result.result == {"stored": "hi"}
    rows = _log(ctx.engine)
    assert len(rows) == 1
    row = rows[0]
    assert (row.actor, row.action, row.outcome) == ("profile agent", "test_write", "ok")
    assert row.at is not None
    inputs = json.loads(row.inputs)
    assert inputs == {"text": "hi"}
    assert "sk-123456" not in row.inputs


def test_secret_looking_keys_are_removed_at_every_depth() -> None:
    from spyglass_service.radar.actions.log import redact

    clean = redact({"a": 1, "Password": "x", "nested": {"openrouter_api_key": "k", "ok": [{"token": "t", "v": 2}]},
                    "secret_note": "s", "authorization": "a",
                    "key": "models", "app_password": "p", "apikey": "z", "Token": "t",
                    "secret": "s"})
    assert clean == {"a": 1, "nested": {"ok": [{"v": 2}]}}


def test_a_failed_write_is_recorded_with_its_outcome(reg, ctx) -> None:
    run_action(ctx, "test_write", {"text": "plain"}, actor="t")
    rows = _log(ctx.engine)
    assert len(rows) == 1 and rows[0].outcome == "failed: That cannot be done because of a plain reason."


def test_a_read_adds_no_row(reg, ctx) -> None:
    assert run_action(ctx, "test_read", {"text": "a"}, actor="t").ok
    assert _log(ctx.engine) == []


def test_registering_a_name_twice_is_an_error(reg) -> None:
    with pytest.raises(ValueError):
        registry.register(Action("test_read", "test", "Again.", _In, False, _read))


def test_lookup_by_name_and_by_page(reg) -> None:
    assert registry.get_action("test_read").summary == "Reads a probe."
    assert [a.name for a in registry.actions_for("test")] == ["test_write", "test_read"]
    assert registry.actions_for("other") == []
    assert [a.name for a in registry.all_actions()] == ["test_write", "test_read"]
    with pytest.raises(KeyError):
        registry.get_action("nope")


def test_describe_gives_name_summary_and_the_json_form_of_the_inputs(reg) -> None:
    rows = describe(registry.actions_for("test"))
    assert [r["name"] for r in rows] == ["test_write", "test_read"]
    assert rows[0]["summary"] == "Writes a probe."
    schema = rows[0]["input_schema"]
    assert schema["type"] == "object" and "text" in schema["properties"]
    json.dumps(rows)  # a model can be sent it


def test_missing_inputs_give_a_plain_error_for_none_args(reg, ctx) -> None:
    assert run_action(ctx, "test_read", None, actor="t").error is not None  # text is required


class _Thing:
    """An object that JSON cannot write."""

    def __repr__(self) -> str:
        return "<thing>"


class _Loose(BaseModel):
    """Inputs that accept any value, to test what the record does with odd ones."""

    value: object = None


def _loose(ctx: ActionContext, args: _Loose) -> dict:
    """Succeed."""
    return {"ok": True}


@pytest.mark.parametrize("odd", [{1, 2}, b"\xff\x00bytes", _Thing(), {(1, 2): "tuple key"}, [{3}]])
def test_a_value_json_cannot_write_never_breaks_run_action(reg, ctx, odd) -> None:
    registry.register(Action("test_loose", "test", "Takes anything.", _Loose, True, _loose))
    result = run_action(ctx, "test_loose", {"value": odd}, actor="a")
    assert result.ok
    rows = _log(ctx.engine)
    assert len(rows) == 1 and rows[0].outcome == "ok"
    json.loads(rows[0].inputs)


def test_a_circular_value_never_breaks_run_action(reg, ctx) -> None:
    registry.register(Action("test_loose", "test", "Takes anything.", _Loose, True, _loose))
    loop: list = []
    loop.append(loop)
    assert run_action(ctx, "test_loose", {"value": loop}, actor="a").ok
    assert len(_log(ctx.engine)) == 1


def test_a_profile_write_with_a_set_among_its_inputs_does_not_raise(engine, tmp_path) -> None:
    real = ActionContext(engine, make_settings(tmp_path), None)
    result = run_action(real, "profile_add_avoid", {"text": "x", "extra": {1, 2}}, actor="a")
    assert not result.ok  # an unknown field is an error, and the record still works
    assert len(_log(engine)) == 1


def test_an_unknown_field_name_is_kept_short_in_the_error_and_the_record(reg, ctx) -> None:
    class _Strict(BaseModel):
        """Strict inputs."""

        model_config = {"extra": "forbid"}
        text: str = ""

    registry.register(Action("test_strict", "test", "Strict.", _Strict, True, _read_strict))
    name = "attacker " + "A" * 300
    result = run_action(ctx, "test_strict", {"text": "ok", name: "payload text"}, actor="a")
    assert not result.ok
    assert name not in result.error and len(result.error) < 200
    row = _log(ctx.engine)[0]
    assert name not in row.outcome and "attacker" not in row.inputs and "payload" not in row.inputs
    assert json.loads(row.inputs) == {"text": "ok", "unknown": "1 unknown field"}


def _read_strict(ctx: ActionContext, args: BaseModel) -> dict:
    """Succeed."""
    return {}


def test_an_unknown_action_name_is_not_echoed_in_full(reg, ctx) -> None:
    result = run_action(ctx, "x" * 500, {}, actor="a")
    assert not result.ok and len(result.error) < 120


def test_an_input_filter_limits_what_is_stored(reg, ctx) -> None:
    from spyglass_service.radar.actions import log

    log.set_input_filter("test_write", lambda args: {"text": args.get("text"), "dropped": 1})
    try:
        run_action(ctx, "test_write", {"text": "hi"}, actor="a")
    finally:
        log.INPUT_FILTERS.pop("test_write", None)
    assert json.loads(_log(ctx.engine)[0].inputs) == {"text": "hi", "dropped": 1}


def test_the_context_carries_an_optional_conversation_that_defaults_to_none(engine, tmp_path) -> None:
    assert ActionContext(engine, make_settings(tmp_path), None).thread_id is None
    assert ActionContext(engine, make_settings(tmp_path), None, thread_id=7).thread_id == 7
