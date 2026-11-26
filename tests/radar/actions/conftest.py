"""Fixtures shared by the action tests of the Sources, Watch and reading pages."""

import pytest

from spyglass_service.radar.actions.registry import ActionContext, run_action

from ..test_assist_support import make_settings


@pytest.fixture
def source_ctx(engine, tmp_path) -> ActionContext:
    """A context over a database with nothing in it and settings that keep their data in tmp_path."""
    return ActionContext(engine, make_settings(tmp_path), None)


def run(ctx: ActionContext, action: str, /, **args):
    """Run one action as the test actor."""
    return run_action(ctx, action, args, actor="test")


def in_conversation(ctx: ActionContext, thread_id: int | None) -> ActionContext:
    """The same context for an agent working in one conversation (the tool server has none)."""
    import dataclasses

    if any(f.name == "thread_id" for f in dataclasses.fields(ActionContext)):
        return dataclasses.replace(ctx, thread_id=thread_id)

    @dataclasses.dataclass(frozen=True)
    class _Threaded(ActionContext):
        """A context with a conversation, for a registry that does not carry one itself."""

        thread_id: int | None = None

    return _Threaded(ctx.engine, ctx.settings, ctx.app_state, thread_id)
