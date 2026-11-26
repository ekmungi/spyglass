"""A sample profile for tests: Spyglass has no built-in profile, so a test that needs one stores this."""

import copy

from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.radar.models import RadarDoc, dumps
from spyglass_service.radar.profile_defaults import PROFILE_KEY

SAMPLE_PROFILE: dict = {
    "version": 1,
    "statement": ("Someone who follows AI closely and builds with AI agents, and wants a short "
                  "daily picture of AI and the fields they care about."),
    "sections": [
        {"key": "models", "label": "Models & platforms",
         "description": "Major model releases and platform or product updates from AI companies."},
        {"key": "labs", "label": "Labs & research",
         "description": "What the major AI research labs publish: blog posts, notable research, "
                        "technical reports."},
        {"key": "agents", "label": "Building with agents",
         "description": "Practical agent engineering: harnesses, MCP servers, coding agents, "
                        "skills, memory, how-to guides and useful repositories."},
        {"key": "health", "label": "Healthcare AI & medtech",
         "description": "AI in healthcare and medical imaging; validation and regulation of "
                        "AI systems used in clinical settings."},
        {"key": "industry", "label": "Industry & use cases",
         "description": "How companies in different industries put AI to use; adoption reports "
                        "and case studies."},
        {"key": "direction", "label": "Where AI is heading",
         "description": "Strategy, economics, policy and well-argued views on the direction of "
                        "the AI industry."},
    ],
    "topics": [
        {"name": "New model releases", "section": "models"},
        {"name": "Open-weights models", "section": "models"},
        {"name": "Agent tooling and coding agents", "section": "agents"},
        {"name": "Evaluation methods for AI systems", "section": "labs"},
        {"name": "AI in medical imaging", "section": "health"},
        {"name": "AI regulation", "section": "health"},
        {"name": "AI in science", "section": "industry"},
        {"name": "Industry adoption of AI", "section": "industry"},
    ],
    "avoid": [
        "Consumer gadget deals and reviews", "Games, puzzles and entertainment",
        "Sports", "Celebrity and lifestyle", "Generic listicles with no new information",
    ],
}


def store_sample_profile(engine: Engine, profile: dict | None = None) -> dict:
    """Store `profile` (the sample by default) as the reader's profile and return it."""
    doc = copy.deepcopy(profile or SAMPLE_PROFILE)
    with Session(engine) as session:
        row = session.get(RadarDoc, PROFILE_KEY)
        if row is None:
            session.add(RadarDoc(key=PROFILE_KEY, body=dumps(doc)))
        else:
            row.body = dumps(doc)
            session.add(row)
        session.commit()
    return doc


def with_secrets(settings, **values):
    """A copy of `settings` carrying secret values (their fields only accept the environment names)."""
    return settings.model_copy(update=values)
