"""A data folder made before the Following page opens by itself and shows its old content in the new places."""

from fastapi.testclient import TestClient
from sqlmodel import Session, text

from spyglass_service.app import create_app
from spyglass_service.config import Settings
from spyglass_service.db import create_db_engine, init_db
from spyglass_service.radar.setup_state import setup_state

from .profile_support import SAMPLE_PROFILE, store_sample_profile

_OLD_FEED = ("INSERT INTO feed (feed_url, name, name_overridden, kind, enabled, last_fetch_status, added_via,"
             " search_text, created_at, updated_at) VALUES ('{url}', '{name}', 0, '{kind}', 1, 'ok', 'manual', '',"
             " '2026-01-01 00:00:00', '2026-01-01 00:00:00')")


def _make_old_folder(settings: Settings) -> None:
    """Write a database the way release 0.43.0 left it: no `areas` or `source_kind` column on `feed`.

    The tables are made by the current code and the two new columns are then dropped, because the
    rest of the schema did not change; the rows are inserted by plain SQL that never names them.
    """
    engine = create_db_engine(settings.db_path)
    init_db(engine)
    store_sample_profile(engine)
    with Session(engine) as session:
        session.exec(text("ALTER TABLE feed DROP COLUMN areas"))
        session.exec(text("ALTER TABLE feed DROP COLUMN source_kind"))
        for url, name, kind in (("https://journal.test/feed.xml", "A Journal", "rss"),
                                ("https://news.test/atom", "Daily News", "atom"),
                                ("spyglass-builtin:hacker_news", "Hacker News", "hacker_news"),
                                ("spyglass-builtin:community_papers", "Community papers", "community_papers")):
            session.exec(text(_OLD_FEED.format(url=url, name=name, kind=kind)))
        session.commit()
        columns = {row[1] for row in session.exec(text("PRAGMA table_info(feed)")).all()}
    assert not {"areas", "source_kind"} & columns
    engine.dispose()


def test_an_old_folder_opens_and_lists_its_content_in_the_new_places(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    _make_old_folder(settings)

    with TestClient(create_app(settings, skip_startup_embed=True)) as client:
        response = client.get("/api/radar/following")
        assert response.status_code == 200
        page = response.json()

        # The sections are the areas, in their order, with their descriptions.
        assert [a["key"] for a in page["areas"]] == [s["key"] for s in SAMPLE_PROFILE["sections"]]
        assert [a["label"] for a in page["areas"]] == [s["label"] for s in SAMPLE_PROFILE["sections"]]
        assert page["areas"][3]["description"] == SAMPLE_PROFILE["sections"][3]["description"]
        # The topics are their details.
        for area in page["areas"]:
            expected = [t["name"] for t in SAMPLE_PROFILE["topics"] if t["section"] == area["key"]]
            assert area["details"] == expected
        # The feeds are not yet assigned; the two built-in services serve every area.
        assert sorted(s["name"] for s in page["unassigned"]) == ["A Journal", "Daily News"]
        assert sorted(s["builtin"] for s in page["general"]) == ["community_papers", "hacker_news"]
        assert all(a["sources"] == [] for a in page["areas"])
        assert all(s["kind"] is None and s["areas"] == [] for s in page["unassigned"] + page["general"])
        # old, never given a story: the rule for quiet applies (a feed older than 14 days that brought nothing)
        assert [s["state"] for s in page["unassigned"]] == ["quiet", "quiet"]

        # Nothing about the old content changed, and the old feed list answers as before.
        feeds = client.get("/api/feeds").json()
        assert len(feeds) == 4 and all(f["areas"] == [] for f in feeds)
        assert {f["name"] for f in feeds} >= {"A Journal", "Daily News"}

    # The set-up state reads the same old profile: the statement and the sections both count.
    engine = create_db_engine(settings.db_path)
    state = setup_state(engine, settings)
    assert state["introduced"] is True and state["areas"] is True and state["profile"] is True
    assert state["sources"] is True
    engine.dispose()


def test_a_second_start_of_the_old_folder_changes_nothing_more(tmp_path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path / "data", radar_scheduler=False)
    _make_old_folder(settings)
    for _ in range(2):  # the added columns are applied once; starting again is harmless
        with TestClient(create_app(settings, skip_startup_embed=True)) as client:
            page = client.get("/api/radar/following").json()
            assert len(page["unassigned"]) == 2 and len(page["general"]) == 2
