"""The OpenAI Codex command line (`codex exec`) as an assistant engine, for ChatGPT plans.

UNTESTED against a real installation: Codex is not installed on the machine this was written
on. It follows OpenAI's public non-interactive-mode documentation, which describes:
  codex exec [flags] "<prompt>" | codex exec -    (prompt from standard input with "-")
  --json                 standard output becomes JSON Lines
  --sandbox read-only    the documented default, set explicitly here
  --skip-git-repo-check  allow running outside a Git repository
  codex exec resume <SESSION_ID> "<prompt>"   continue an earlier session
Events seen with --json: thread.started (thread_id), turn.started, item.started and
item.completed (item.type "agent_message" carries the text; others are reasoning, command
execution and so on), turn.completed (usage), turn.failed and error.
Codex has no documented switch that removes its tools, and `--sandbox read-only` still lets it
read files. A run is therefore stopped at the first step that is neither the answer nor
reasoning (`TEXT_ITEMS`), the process is ended, and the reader is told. The process also gets no
environment variable named like a secret. These rules are untested against real Codex too, and
they act after a step has begun, so they are a second line of defence and not a tool-free mode.
Not confirmed by that page: the `--model` spelling, the `error` / `turn.failed` fields (read
defensively here), and whether `resume` accepts the same flags after it (they are placed before
it). Codex emits whole messages, not token deltas, so the answer arrives in one piece.
"""

import json
import logging
import os
import shutil
from collections.abc import Iterator
from pathlib import Path

from spyglass_service.config import Settings
from spyglass_service.radar.assist.engines.base import StreamEvent
from spyglass_service.radar.assist.engines.process import ChildProcess
from spyglass_service.radar.assist.engines.safe_args import assert_cmd_safe, valid_model, valid_session

logger = logging.getLogger(__name__)

TIMEOUT_S = 300.0
# "default" means: do not pass --model, let Codex use the model of the reader's plan.
DEFAULT_MODEL = "default"
MODELS: list[dict] = [{"id": DEFAULT_MODEL, "label": "Codex default model"}]
# What the reader sees when no codex program is known: the path they gave comes first, then PATH.
NOT_FOUND = ("The codex command was not found on this computer. Enter its path on Settings, "
             "AI engines, then switch it on.")
# Codex has no switch that removes its tools, and its read-only mode still lets it read files.
# So a run is stopped at the first step that is not text, as for Antigravity.
TOOL_REFUSED = "Codex tried to use a tool and was refused. The answer was discarded."
# The only kinds of step a run may take: the answer, the model's own reasoning, a plan it writes
# down and a notice it prints. None of them reads a file or runs anything.
TEXT_ITEMS = ("agent_message", "reasoning", "todo_list", "error")
# The only environment variables a Codex run receives. Codex signs in by itself, and a program
# that can run commands could read whatever else is there, so secrets are not guessed by their
# names: everything not listed stays behind. These are what a program needs to start, find its
# own files and reach the network.
_ENV_ALLOWED = frozenset({
    "PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC", "TEMP", "TMP", "TMPDIR",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "HOME", "USERNAME", "USER", "LOGNAME", "APPDATA",
    "LOCALAPPDATA", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)", "COMMONPROGRAMFILES",
    "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE", "OS", "LANG", "LC_ALL", "TZ", "SHELL",
    "TERM", "XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_CACHE_HOME", "CODEX_HOME", "NO_PROXY",
    "SSL_CERT_FILE", "SSL_CERT_DIR", "NODE_EXTRA_CA_CERTS",
})
# A proxy address is needed behind some networks, but only without a name and password in it.
# A login is written before an "@", with or without "http://" in front, so any "@" rules it out.
_PROXY_NAMES = frozenset({"HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"})


def codex_env() -> dict[str, str]:
    """The child's environment: only the listed variables, and a proxy address without a login."""
    kept: dict[str, str] = {}
    for name, value in os.environ.items():
        upper = name.upper()
        if upper in _ENV_ALLOWED or (upper in _PROXY_NAMES and "@" not in value):
            kept[name] = value
    return kept


def find_codex(settings=None) -> str | None:
    """The codex command: the path the reader gave, else PATH; None when it is absent.

    A given path that no longer holds a file counts as absent: the reader chose that program,
    so Spyglass does not quietly run another one in its place.
    """
    given = getattr(settings, "codex_command", None)
    if given:
        return str(given) if Path(given).is_file() else None
    return shutil.which("codex")


def parse_line(line: str, state: dict) -> list[StreamEvent]:
    """Turn one JSONL line from `codex exec --json` into events (see the module docstring)."""
    try:
        obj = json.loads(line)
    except ValueError:
        return []
    if not isinstance(obj, dict):
        return []
    kind = obj.get("type")
    item = obj.get("item")
    if isinstance(item, dict) and item.get("type") not in TEXT_ITEMS:
        # A command, a file or any other tool, whatever kind of event reports it: stop here.
        state["finished"] = True
        return [StreamEvent.error(TOOL_REFUSED)]
    if kind == "thread.started" and obj.get("thread_id"):
        return [StreamEvent.session(str(obj["thread_id"]))]
    if kind == "item.completed":
        item = item if isinstance(item, dict) else {}
        if item.get("type") == "agent_message" and item.get("text"):
            state["text"] = True
            return [StreamEvent.delta(str(item["text"]))]
        return []
    if kind == "turn.completed":
        state["finished"] = True
        if state.get("text"):
            return [StreamEvent.done()]
        return [StreamEvent.error("Codex finished without an answer.")]
    if kind in ("turn.failed", "error"):
        state["finished"] = True
        raw = obj.get("message") or (obj.get("error") or {}).get("message") or "Codex reported an error"
        return [StreamEvent.error(f"Codex: {' '.join(str(raw).split())[:240]}")]
    return []


class CodexCliEngine:
    """Answers with the reader's installed Codex command (not tested; see the module docstring)."""

    id = "codex_cli"
    label = "Codex CLI (your ChatGPT plan)"
    kind = "cli"

    def __init__(self, settings: Settings, *, enabled: bool | None = None,
                 models: list[dict] | None = None) -> None:
        """`enabled` overrides settings.assist_codex_cli_enabled; `models` adds named models."""
        self._settings = settings
        self.enabled = settings.assist_codex_cli_enabled if enabled is None else enabled
        self._models = list(models) if models else list(MODELS)

    def models(self) -> list[dict]:
        """The offered models; Codex's own default first."""
        return list(self._models)

    def available(self) -> tuple[bool, str | None]:
        """Usable when the reader has switched it on and the command can be found."""
        if not self.enabled:
            return False, "Switched off. Turn it on to use your Codex installation."
        missing = self.blocked()
        return (False, missing) if missing else (True, None)

    def blocked(self) -> str | None:
        """Why switching the engine on cannot work: the command is missing. None when it is found."""
        return None if self.program() is not None else NOT_FOUND

    def program(self) -> str | None:
        """The codex program a run would start now: the reader's path or the one found; else None."""
        return find_codex(self._settings)

    def command(self, codex: str, model: str, session: str | None) -> list[str]:
        """The argument list for one turn; the prompt is read from standard input ("-").

        Raises ValueError for a model name or session id that is not a plain token, and for a
        batch-file command whose arguments carry cmd metacharacters.
        """
        if model and not valid_model(model):
            raise ValueError("That model name is not valid.")
        if session and not valid_session(session):
            raise ValueError("That session id is not valid.")
        args = [codex, "exec", "--json", "--sandbox", "read-only", "--skip-git-repo-check"]
        if model and model != DEFAULT_MODEL:
            args += ["--model", model]
        if session:
            args += ["resume", session]
        args = args + ["-"]
        assert_cmd_safe(args)
        return args

    def stream(
        self,
        *,
        system: str,
        messages: list[dict],
        model: str,
        session: str | None = None,
    ) -> Iterator[StreamEvent]:
        """Stream one answer (arrives as a whole message); kills the process on close."""
        ok, reason = self.available()
        if not ok:
            yield StreamEvent.error(reason or "Codex is not available.")
            return
        if model and not valid_model(model):
            yield StreamEvent.error("That model name is not valid for Codex.")
            return
        if session and not valid_session(session):
            session = None  # a stored id of an unknown shape is never passed on; start afresh
        cwd = self._settings.data_dir / "assist_cwd"
        cwd.mkdir(parents=True, exist_ok=True)
        latest = messages[-1]["content"] if messages else ""
        if session:
            prompt = latest
        else:
            history = "\n\n".join(
                f"{'Reader' if m['role'] == 'user' else 'Assistant'}: {m['content']}"
                for m in messages[:-1])
            prompt = "\n\n".join(p for p in (
                f"<instructions_and_context>\n{system}\n</instructions_and_context>",
                f"<earlier_conversation>\n{history}\n</earlier_conversation>" if history else "",
                latest) if p)
        child = ChildProcess(self.command(self.program() or "codex", model, session), cwd=cwd,
                             env=codex_env(), stdin_text=prompt)
        state: dict = {}
        try:
            for line in child.lines(timeout_s=TIMEOUT_S):
                if line is None:
                    yield StreamEvent.ping()
                    continue
                for event in parse_line(line, state):
                    if event.kind == "error":
                        # End the process before anyone hears of it: a refused tool step must
                        # not keep running while the reader's side handles the message.
                        child.close()
                    yield event
                    if event.kind in ("done", "error"):
                        return
            if not state.get("finished"):
                tail = " ".join(child.stderr_tail.split())[-200:]
                yield StreamEvent.error(f"Codex stopped without an answer. {tail}".strip())
        except TimeoutError:
            yield StreamEvent.error("Codex took too long and was stopped.")
        finally:
            child.close()
