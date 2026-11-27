"""Fixtures shared by the radar tests."""

import pytest


@pytest.fixture(autouse=True)
def _no_real_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Answer every host-name lookup with a fixed public address, so no test touches DNS.

    Tests that need a name to resolve to a private address patch `netguard.resolve` themselves.
    """
    monkeypatch.setattr(
        "spyglass_service.radar.netguard.resolve", lambda host: ["93.184.216.34"]
    )


@pytest.fixture(autouse=True)
def _fresh_provider_memory():
    """Forget which AI providers were unavailable, so one test never affects the next."""
    from spyglass_service.radar import llm_chain

    llm_chain.COOLDOWNS.reset()
    yield
    llm_chain.COOLDOWNS.reset()


@pytest.fixture(autouse=True)
def _no_local_ai_servers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Report a local AI server (Ollama, LM Studio) as not running unless the test gives a transport.

    The set-up check lists the engines, which probes the local ports; a test must not depend on
    what happens to run on the computer that runs it.
    """
    from spyglass_service.radar.assist.engines.openai_compat import OpenAICompatEngine

    real = OpenAICompatEngine._probe

    def probe(self):
        """The real probe when the test supplied a transport; otherwise "not running"."""
        return real(self) if self._transport is not None else None

    monkeypatch.setattr(OpenAICompatEngine, "_probe", probe)


@pytest.fixture(autouse=True)
def _set_up_by_default(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Treat Spyglass as set up, so tests of other behaviour are not stopped by the set-up gate.

    A test module that tests the gate itself sets `REAL_SETUP_STATE = True` and gets the real one.
    """
    if getattr(request.module, "REAL_SETUP_STATE", False):
        return
    ready = {"assistant_engine": True, "judging_engine": True, "introduced": True, "areas": True,
             "profile": True, "sources": True, "ready": True, "missing": []}
    monkeypatch.setattr("spyglass_service.radar.scheduler.setup_state", lambda engine, settings: ready)
    for target in ("sources.require_ready", "briefs.require_ready",
                   "watch.require_judging_engine", "watch_manage.require_judging_engine",
                   "assist.require_assistant_engine"):
        monkeypatch.setattr(f"spyglass_service.radar.api.{target}", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _no_local_ai_commands(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pretend the Claude Code and Antigravity commands are not installed on this computer.

    Whether a provider is ready decides which one judges and whether Spyglass counts as set up,
    so a test must not depend on what is installed where it runs. A test that needs one patches it.
    """
    monkeypatch.setattr("spyglass_service.radar.llm_chain._find_claude", lambda settings: None)
    monkeypatch.setattr("spyglass_service.radar.llm_chain._agy_ready",
                        lambda settings: (False, "Antigravity is not installed."))
