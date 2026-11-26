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
