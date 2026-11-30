"""The two resets of Settings, "Danger zone": what each one removes and what each one keeps.

Each test seeds a little of everything on a scratch folder (a row in every table, one document under
every key, files, key store entries and a saved settings file), resets, and counts what is left.
"""

import re
import sqlite3

import keyring
import pytest

from .reset_support import (
    DOCS, MARKERS, OTHER_KEY, OTHER_SERVICE, OWN_KEYS, SEEDED_FILES, SERVICE, counts_left, doc_keys,
    present_files, reset, run_log_sources, seed_everything, table_counts,
)
from . import reset_support as support

# The fixtures live in the support module; naming them here makes them this module's.
rig = support.rig
env_rig = support.env_rig
no_keys_in_the_environment = support.no_keys_in_the_environment

ID_DOCS = {"agents:last_conversation_id", "agents:last_proposal_id"}
BACKUP_NAME = re.compile(r"^before-reset-\d{8}-\d{6}(-\d+)?\.db\.gz$")


def test_the_answer_has_the_agreed_shape(rig) -> None:
    seed_everything(rig)
    answer = reset(rig, "data")
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert {"done", "scope", "backup", "kept", "removed"} <= set(body)
    assert body["done"] is True and body["scope"] == "data"
    assert BACKUP_NAME.match(body["backup"])
    for field in ("kept", "removed"):
        assert body[field] and all(isinstance(line, str) and line for line in body[field])


def test_reset_my_data_empties_every_table_but_the_cost_record_and_the_one_time_markers(rig) -> None:
    seed_everything(rig)
    assert all(count >= 1 for count in table_counts(rig.engine).values())
    assert reset(rig, "data").status_code == 200
    assert set(counts_left(rig.engine)) == {"usagecall", "runlog", "radardoc"}
    assert run_log_sources(rig.engine) == set(MARKERS)


def test_reset_my_data_keeps_the_engines_document_and_the_counters_and_writes_a_marker(rig) -> None:
    seed_everything(rig)
    reset(rig, "data")
    assert doc_keys(rig.engine) == {"engines", "upgrade_070"} | ID_DOCS
    from sqlmodel import Session

    from spyglass_service.radar.models import RadarDoc, loads

    with Session(rig.engine) as session:
        assert loads(session.get(RadarDoc, "agents:last_conversation_id").body) == 7
        assert loads(session.get(RadarDoc, "agents:last_proposal_id").body) == 3
        assert loads(session.get(RadarDoc, "upgrade_070").body)["new_folder"] is True
        assert "custom-lab" in loads(session.get(RadarDoc, "engines").body)["engines"]


def test_reset_my_data_removes_the_collected_files_and_keeps_the_rest(rig) -> None:
    seed_everything(rig)
    reset(rig, "data")
    kept = {name for name, keeps in SEEDED_FILES.items() if keeps}
    assert present_files(rig.data) == kept
    # The folders that held only removed files are gone with them.
    for folder in ("media/from_you", "img_cache", "pdf_cache", "import_staging", "agent_attachments/3"):
        assert not (rig.data / folder).exists()


def test_reset_my_data_keeps_every_key_and_every_setting(rig) -> None:
    seed_everything(rig)
    reset(rig, "data")
    for name in OWN_KEYS:
        assert keyring.get_password(SERVICE, name) == f"synthetic-{name}"
    assert (rig.data / "settings.json").read_text(encoding="utf-8") == '{"radar_brief_time": "05:15"}'
    assert rig.settings.radar_brief_time == "05:15"


def test_reset_everything_empties_every_table_but_the_counters_and_the_markers(rig) -> None:
    seed_everything(rig)
    assert reset(rig, "everything").status_code == 200
    assert set(counts_left(rig.engine)) == {"runlog", "radardoc"}
    assert run_log_sources(rig.engine) == set(MARKERS)
    assert doc_keys(rig.engine) == {"upgrade_070"} | ID_DOCS


def test_reset_everything_removes_the_settings_file_and_what_reset_my_data_removes(rig) -> None:
    seed_everything(rig)
    reset(rig, "everything")
    kept = {name for name, keeps in SEEDED_FILES.items() if keeps and name != "settings.json"}
    assert present_files(rig.data) == kept


def test_reset_everything_removes_the_keys_of_this_service_name_only(rig) -> None:
    seed_everything(rig)
    reset(rig, "everything")
    for name in OWN_KEYS:
        assert keyring.get_password(SERVICE, name) is None, name
    # Another copy's key and an entry that no engine or connector owns are not Spyglass's to remove.
    assert keyring.get_password(OTHER_SERVICE, OTHER_KEY[0]) == OTHER_KEY[1]
    assert keyring.get_password(SERVICE, "not-ours-by-name") == "synthetic-unlisted"


def test_reset_everything_puts_the_running_settings_back_to_the_start(rig) -> None:
    seed_everything(rig)
    reset(rig, "everything")
    assert rig.settings.radar_brief_time == "06:30"
    assert rig.client.get("/api/settings").json()["radar_brief_time"] == "06:30"
    assert not rig.settings.overlay_path.exists()


def test_a_key_from_the_environment_stays_and_the_answer_says_so(env_rig) -> None:
    keyring.set_password(SERVICE, "anthropic", "synthetic-saved-key")
    body = reset(env_rig, "everything").json()
    assert env_rig.settings.anthropic_api_key == "synthetic-environment-key"
    assert keyring.get_password(SERVICE, "anthropic") is None
    assert any("Anthropic" in line and "environment" in line for line in body["kept"])
    assert "synthetic-environment-key" not in str(body)


def test_no_key_from_the_environment_means_no_such_line(rig) -> None:
    seed_everything(rig)
    body = reset(rig, "everything").json()
    assert not any("environment" in line for line in body["kept"])


def test_the_lists_in_the_answer_differ_by_scope(rig) -> None:
    seed_everything(rig)
    first = reset(rig, "data").json()
    second = reset(rig, "everything").json()
    assert any("engine" in line.lower() for line in first["kept"])
    assert not any("engine" in line.lower() for line in second["kept"] if "environment" not in line)
    assert any("key" in line.lower() for line in second["removed"])


def test_a_reset_a_second_time_works_and_makes_its_own_backup(rig) -> None:
    seed_everything(rig)
    first = reset(rig, "data").json()["backup"]
    second = reset(rig, "data").json()["backup"]
    assert first != second
    assert {first, second} <= {path.name for path in (rig.data / "backups").iterdir()}


def test_every_table_is_either_emptied_or_named_as_kept() -> None:
    from sqlmodel import SQLModel

    import spyglass_service.radar.filing_queue  # noqa: F401
    import spyglass_service.radar.filing_tables  # noqa: F401
    import spyglass_service.radar.models  # noqa: F401
    import spyglass_service.radar.usage  # noqa: F401
    from spyglass_service.radar.data_reset import plan

    every = set(SQLModel.metadata.tables)
    classified = set(plan.DATA_TABLES) | set(plan.KEPT_BY_DATA_RESET) | {plan.DOCUMENT_TABLE}
    assert every == classified, every ^ classified
    assert not set(plan.DATA_TABLES) & set(plan.KEPT_BY_DATA_RESET)


def test_the_seed_gave_every_document_key_a_row(rig) -> None:
    seed_everything(rig)
    assert doc_keys(rig.engine) == set(DOCS)


def test_the_backup_opens_and_holds_what_was_there(rig) -> None:
    seed_everything(rig)
    from spyglass_service.backup import opened_backup

    name = reset(rig, "everything").json()["backup"]
    with opened_backup(rig.data / "backups" / name) as plain:  # the copy is stored compressed
        connection = sqlite3.connect(plain)
        try:
            assert connection.execute("PRAGMA quick_check").fetchone()[0] == "ok"
            assert connection.execute("SELECT COUNT(*) FROM item").fetchone()[0] == 1
            assert connection.execute("SELECT COUNT(*) FROM runlog").fetchone()[0] >= 3
            assert connection.execute("SELECT COUNT(*) FROM radardoc").fetchone()[0] == len(DOCS)
        finally:
            connection.close()
    assert table_counts(rig.engine)["item"] == 0


def test_the_reset_backup_is_never_rotated_away_and_older_backups_stay(rig) -> None:
    from spyglass_service.backup import backup_db

    seed_everything(rig)
    name = reset(rig, "data").json()["backup"]
    for _ in range(12):
        backup_db(rig.settings.db_path, backups_dir=rig.settings.backups_dir, keep=2)
    assert (rig.data / "backups" / name).exists()


@pytest.mark.parametrize("scope", ["data", "everything"])
def test_the_service_keeps_answering_after_a_reset(rig, scope) -> None:
    seed_everything(rig)
    assert reset(rig, scope).status_code == 200
    for path in ("/api/radar/setup", "/api/settings", "/api/radar/engines", "/api/radar/plugins"):
        assert rig.client.get(path).status_code == 200, path


def test_the_names_the_reset_keeps_are_the_names_the_product_uses() -> None:
    from spyglass_service.categories import _CATEGORY_MIGRATE_MARKER
    from spyglass_service.radar.agents.ids import _KEYS
    from spyglass_service.radar.assist.registry import DOC_KEY
    from spyglass_service.radar.data_reset import plan
    from spyglass_service.radar.upgrade_070 import UPGRADE_KEY
    from spyglass_service.rebucket import _REBUCKET_MARKER

    assert set(plan.ONE_TIME_MARKERS) == {_CATEGORY_MIGRATE_MARKER, _REBUCKET_MARKER}
    assert set(plan.ID_DOCUMENTS) == set(_KEYS.values())
    assert plan.ENGINES_DOCUMENT == DOC_KEY and plan.UPGRADE_DOCUMENT == UPGRADE_KEY


def test_a_one_off_backup_has_its_own_name_and_is_not_rotated(tmp_path) -> None:
    from datetime import datetime

    from spyglass_service.backup import backup_db, list_backups

    db = tmp_path / "x.db"
    connection = sqlite3.connect(db)
    connection.execute("CREATE TABLE t (a INTEGER)")
    connection.commit()
    connection.close()
    one_off = backup_db(db, keep=-1, stem="before-reset", timestamp=datetime(2026, 1, 2, 3, 4, 5))
    assert one_off.name == "before-reset-20260102-030405.db.gz"
    again = backup_db(db, keep=-1, stem="before-reset", timestamp=datetime(2026, 1, 2, 3, 4, 5))
    assert again.name == "before-reset-20260102-030405-1.db.gz"
    for second in range(10):
        backup_db(db, keep=1, timestamp=datetime(2026, 1, 2, 3, 5, second))
    assert one_off.exists() and again.exists()
    assert all(path.name.startswith("spyglass-") for path in list_backups(tmp_path / "backups"))
