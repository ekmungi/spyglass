"""The story read of the Following page: the headlines Spyglass kept for one area.

`sources_area_stories` answers with the headlines of the stories that were judged into one area and
kept (not judged out) in the last 30 days, best first. The Following assistant uses it to see which
narrower subjects an area really brings, so it can suggest details from them. Headlines come from
the sites Spyglass reads, so this read counts as outside text: it comes back marked as data and
raises the conversation's level, like the feed list.
"""

from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict
from sqlmodel import select

from spyglass_service.models import Item
from spyglass_service.radar.actions.area_actions import AreaKey
from spyglass_service.radar.actions.registry import Action, ActionContext, ActionError, register
from spyglass_service.radar.models import Assessment
from spyglass_service.radar.profile_defaults import profile_sections

PAGE = "sources"
# How far back the read looks, and the most headlines it answers with: enough to see an area's
# subjects, few enough to stay a small part of what the model is sent.
STORY_DAYS = 30
MAX_STORIES = 40


class AreaStoriesInput(BaseModel):
    """An area, by its key."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    key: AreaKey


def _stories(ctx: ActionContext, args: AreaStoriesInput) -> dict:
    """The headlines kept for one area in the last 30 days, best first; an unknown key is refused."""
    since = (datetime.now(UTC) - timedelta(days=STORY_DAYS)).replace(tzinfo=None)
    with ctx.session() as session:
        if args.key not in [s.get("key") for s in profile_sections(session)]:
            raise ActionError(f"There is no area with the key {args.key}.")
        rows = session.exec(
            select(Assessment.headline, Item.title)
            .join(Item, Item.id == Assessment.item_id)
            .where(Item.fetched_at >= since, Assessment.section == args.key, Assessment.tier != "out")
            .order_by(Assessment.score.desc(), Item.fetched_at.desc())  # type: ignore[attr-defined]
            .limit(MAX_STORIES)).all()
    stories = [text for text in ((headline or title or "").strip() for headline, title in rows) if text]
    return {"area": args.key, "days": STORY_DAYS, "stories": stories}


register(Action(
    "sources_area_stories", PAGE,
    "Read the headlines of the stories Spyglass kept for one area in the last 30 days, best first, "
    "by the area's key. Use it to see which narrower subjects the area's sources really bring.",
    AreaStoriesInput, False, _stories))
