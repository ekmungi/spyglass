"""The settings file, and taking over the one an older Spyglass left."""

import json
from pathlib import Path

import pytest

from spyglass_service.launch.settings_file import (
    HOME_VAR,
    ConfigError,
    LaunchSettings,
    config_path,
    default_data_dir,
    former_config_path,
    home,
    load_settings,
    save_settings,
)


@pytest.fixture
def path(tmp_path: Path) -> Path:
    """A settings file in a home folder that does not exist yet."""
    return tmp_path / "home" / "config.json"


@pytest.fixture
def former(tmp_path: Path) -> Path:
    """Where an older Spyglass would have left its settings."""
    return tmp_path / "older" / "desktop.json"


def _write(path: Path, body: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding=encoding)


def test_the_home_folder_can_be_named(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv(HOME_VAR, str(tmp_path))
    assert home() == tmp_path and config_path() == tmp_path / "config.json"


def test_the_usual_home_folder_is_in_the_users_folder(monkeypatch) -> None:
    monkeypatch.delenv(HOME_VAR, raising=False)
    assert home() == Path.home() / ".spyglass"


def test_settings_round_trip_spaces_and_other_letters(path: Path, former: Path) -> None:
    settings = LaunchSettings(data_dir=Path("C:/Users/me/My Spyglaß data"),
                              vault_path=Path("C:/Vault Ünï"), port=7790)
    save_settings(settings, path)
    assert "Spyglaß" in path.read_text(encoding="utf-8")
    assert load_settings(path, former) == settings
    assert [p.name for p in path.parent.iterdir()] == ["config.json"]


def test_no_file_at_all_is_a_first_start_and_writes_nothing(path: Path, former: Path) -> None:
    assert load_settings(path, former) == LaunchSettings(
        data_dir=default_data_dir(path), first_start=True)
    assert not path.exists()


@pytest.mark.parametrize("body", ["{}", '{"data_dir": null, "vault_path": null, "port": 7790}',
                                  '{"data_dir": ""}'])
def test_a_file_naming_no_data_folder_is_a_first_start(path: Path, former: Path, body: str) -> None:
    _write(path, body)
    found = load_settings(path, former)
    assert found.first_start is True and found.data_dir == path.parent / "data"


def test_the_older_settings_are_taken_over_once(path: Path, former: Path, tmp_path: Path) -> None:
    data = tmp_path / "older data"
    _write(former, json.dumps({"data_dir": str(data), "vault_path": str(tmp_path), "port": 7790}))
    expected = LaunchSettings(data_dir=data, vault_path=tmp_path, port=7790)
    assert load_settings(path, former) == expected
    former.unlink()
    assert load_settings(path, former) == expected


def test_the_new_file_wins_over_the_older_one(path: Path, former: Path, tmp_path: Path) -> None:
    _write(former, json.dumps({"data_dir": str(tmp_path / "older")}))
    save_settings(LaunchSettings(data_dir=tmp_path / "chosen"), path)
    assert load_settings(path, former).data_dir == tmp_path / "chosen"


def test_an_older_first_start_without_data_stays_a_first_start(path: Path, former: Path) -> None:
    _write(former, '{"data_dir": null, "port": 7790}')
    found = load_settings(path, former)
    assert found == LaunchSettings(data_dir=path.parent / "data", port=7790, first_start=True)
    former.unlink()
    # The service reads the new file alone, so the port the session waits on must stand there.
    assert load_settings(path, former) == found


def test_older_data_beside_the_older_file_is_kept_in_use(path: Path, former: Path) -> None:
    """An older Spyglass that was never told a folder kept its data beside its settings."""
    _write(former, '{"data_dir": null}')
    _write(former.parent / "data" / "spyglass.db", "a database")
    found = load_settings(path, former)
    assert found.data_dir == former.parent / "data" and found.first_start is False


def test_a_test_run_never_looks_for_older_settings(monkeypatch, tmp_path: Path) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv(HOME_VAR, str(tmp_path / "home"))
    assert former_config_path() is None
    monkeypatch.delenv(HOME_VAR)
    assert former_config_path() == tmp_path / "Spyglass" / "desktop.json"


@pytest.mark.parametrize("body", ["{", '{"data_dir": 5}', "[1]", '{"data_dir": "x", "port": "7"}',
                                  '{"data_dir": "x", "port": true}'])
def test_an_unusable_file_is_refused(path: Path, former: Path, body: str) -> None:
    _write(path, body)
    with pytest.raises(ConfigError):
        load_settings(path, former)


@pytest.mark.parametrize("port", [0, -1, 65536, 100000])
def test_a_port_no_service_can_listen_on_is_refused(path: Path, former: Path, port: int) -> None:
    _write(path, json.dumps({"data_dir": "x", "port": port}))
    with pytest.raises(ConfigError, match="65535"):
        load_settings(path, former)


@pytest.mark.parametrize("encoding", ["utf-16", "cp1252"])
def test_another_encoding_gets_a_message_that_says_utf8(path: Path, former: Path,
                                                        encoding: str) -> None:
    """Windows PowerShell 5.1 writes UTF-16 with `>` and the system's own encoding elsewhere."""
    _write(path, json.dumps({"data_dir": "C:/Users/me/Zoë"}, ensure_ascii=False), encoding)
    with pytest.raises(ConfigError, match="UTF-8"):
        load_settings(path, former)


def test_a_byte_order_mark_is_tolerated(path: Path, former: Path) -> None:
    _write(path, json.dumps({"data_dir": "C:/Zoë", "port": 7790}, ensure_ascii=False), "utf-8-sig")
    assert load_settings(path, former) == LaunchSettings(data_dir=Path("C:/Zoë"), port=7790)
