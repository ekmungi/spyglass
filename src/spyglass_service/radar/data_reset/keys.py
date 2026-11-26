"""The key store part of "Reset everything": which entries are Spyglass's, which key comes from elsewhere.

A key store cannot be listed, so the entries are the names Spyglass files its keys under: one per AI
engine (the built-in ones and the custom servers named in the engine list) and one per connector secret.
Only the entries under this Spyglass's own service name are touched. A key that the environment sets is
not Spyglass's to remove: it is named in the answer and stays. No value is read into the answer or a log.
"""

import logging

from sqlalchemy import Engine
from sqlmodel import Session

from spyglass_service.radar.assist import registry, secrets_store
from spyglass_service.radar.assist.secrets_store import SecretStoreError
from spyglass_service.radar.connector_secrets import SECRET_SETTINGS, connector_secret, entry_name
from spyglass_service.radar.data_reset.plan import CONNECTOR_NAMES, ENGINE_NAMES

logger = logging.getLogger(__name__)


def service_name(settings) -> str:
    """The name this Spyglass files its keys under."""
    return str(getattr(settings, "keyring_service", None) or secrets_store.SERVICE)


def entry_names(engine: Engine) -> list[str]:
    """Every key store entry name Spyglass could have saved: engines first, then connectors.

    Must be read before the engine list is emptied, because the custom servers are named in it.
    """
    with Session(engine) as session:
        engines = registry.known_engine_ids(session)
    return [*dict.fromkeys(engines), *(entry_name(name) for name in SECRET_SETTINGS)]


def key_store_readable(settings, names: list[str]) -> bool:
    """Whether the key store answers for every name (a locked or missing one would not)."""
    service = service_name(settings)
    return all(secrets_store.read_secret(name, service)[1] for name in names)


def environment_keys(settings) -> list[str]:
    """Plain names of the keys that come from this computer's environment, which a reset leaves alone."""
    found = [label for engine_id, label in ENGINE_NAMES.items()
             if getattr(settings, f"{engine_id}_api_key", None)]
    found += [label for name, label in CONNECTOR_NAMES.items()
              if connector_secret(settings, name)[1] == "env"]
    return found


def delete_entries(settings, names: list[str]) -> list[str]:
    """Remove the entries of this service name; returns one sentence for each that could not be removed."""
    service = service_name(settings)
    problems: list[str] = []
    for name in names:
        try:
            secrets_store.delete_secret(name, service)
        except SecretStoreError:
            logger.warning("the key store could not remove an entry")
            problems.append("A key could not be removed from this computer's key store; remove it in the "
                            "settings of the engine or connector it belongs to.")
            break
    return problems
