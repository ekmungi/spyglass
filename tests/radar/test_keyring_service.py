# ruff: noqa: F811
"""Tests for the keyring service name: two names keep separate keys in the same key store."""

from sqlmodel import Session

from spyglass_service.config import Settings
from spyglass_service.radar.assist import registry, secrets_store

from .test_assist_support import clean_assist_env, empty_db as db, make_settings, memory_keyring  # noqa: F401


def test_the_service_name_defaults_to_spyglass() -> None:
    assert Settings(_env_file=None).keyring_service == "spyglass"


def test_the_service_name_can_be_set_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("SPYGLASS_KEYRING_SERVICE", "spyglass-test")
    assert Settings(_env_file=None).keyring_service == "spyglass-test"


def test_secrets_store_files_each_value_under_its_service(memory_keyring) -> None:
    secrets_store.set_secret("openai", "sk-first", "alpha")
    secrets_store.set_secret("openai", "sk-second", "beta")
    assert secrets_store.get_secret("openai", "alpha") == "sk-first"
    assert secrets_store.get_secret("openai", "beta") == "sk-second"
    assert secrets_store.get_secret("openai") is None  # the default name holds nothing
    secrets_store.delete_secret("openai", "alpha")
    assert secrets_store.get_secret("openai", "alpha") is None
    assert secrets_store.get_secret("openai", "beta") == "sk-second"


def test_two_settings_with_different_names_keep_separate_engine_keys(
        tmp_path, db, memory_keyring) -> None:
    first = make_settings(tmp_path, keyring_service="alpha")
    second = make_settings(tmp_path, keyring_service="beta")
    with Session(db) as session:
        registry.configure_engine(first, session, "openai", api_key="sk-first")
        registry.configure_engine(second, session, "openai", api_key="sk-second")
        assert memory_keyring.store[("alpha", "openai")] == "sk-first"
        assert memory_keyring.store[("beta", "openai")] == "sk-second"
        assert registry.resolve_key(first, "openai") == ("sk-first", "keyring")
        assert registry.resolve_key(second, "openai") == ("sk-second", "keyring")
        registry.configure_engine(first, session, "openai", api_key="")
        assert registry.resolve_key(first, "openai") == (None, None)
        assert registry.resolve_key(second, "openai") == ("sk-second", "keyring")
