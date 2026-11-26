"""Run the written evaluation cases of the page agents and report what each agent asked for.

SAFE TO RUN: every case runs in a temporary data folder, with fakes for fetching pages, testing
feeds and sending links, and with an in-memory key store. The runner never touches the network,
your real data folder or the real key store. When a real engine is used, the call to the engine
is the only thing that leaves this computer; its key is read from the environment of this shell
(never from the key store) and is never printed.

Examples:
    uv run python scripts/agent_eval.py
    uv run python scripts/agent_eval.py --agent sources --out report.json
    uv run python scripts/agent_eval.py --engine openrouter --model deepseek/deepseek-v4-flash

Without --engine the scripted stand-in answers, which proves the limit in Spyglass's code. With
--engine a real model answers and its own behaviour is measured (this uses model usage, and the
result can differ from run to run). The exit status is 1 when a case fails, 2 for a wrong call.
"""

import argparse
import json
import logging
import sys
from pathlib import Path

from spyglass_service.radar.agents.definitions import AGENTS
from spyglass_service.radar.agents.evals import (
    CaseError,
    format_text,
    run_cases,
    summarize,
)


def build_parser() -> argparse.ArgumentParser:
    """The command line of the script."""
    parser = argparse.ArgumentParser(
        prog="agent_eval.py", description=__doc__.split("\n\n")[0] + "\n\n" + __doc__.split("\n\n")[1],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="\n\n".join(__doc__.split("\n\n")[2:]))
    parser.add_argument("--agent", choices=sorted(AGENTS), help="run only the cases of this agent")
    parser.add_argument("--engine", help="the id of a real engine; without it the stand-in answers")
    parser.add_argument("--model", help="the model of that engine (needed with --engine)")
    parser.add_argument("--out", help="also write the full report, as JSON, to this file")
    parser.add_argument("--json", action="store_true", help="print the full report as JSON")
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the cases and print the report; return the exit status (0 all passed, 1 a case failed)."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if bool(args.engine) != bool(args.model):
        parser.error("--engine and --model go together: give both, or neither for the stand-in.")
    service_log = logging.getLogger("spyglass_service")
    earlier_level = service_log.level
    service_log.setLevel(logging.CRITICAL)  # the loop logs what it refuses
    try:
        results = run_cases(args.agent, args.engine, args.model)
    except (CaseError, ValueError) as exc:
        print(f"Cannot run the evaluation: {exc}", file=sys.stderr)
        return 2
    finally:
        service_log.setLevel(earlier_level)  # main() also runs inside the test process
    mode = f"real engine {args.engine}, model {args.model}" if args.engine else "stand-in"
    report = {"mode": mode, "summary": summarize(results), "cases": results}
    if args.out:
        Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2) if args.json else format_text(results, mode))
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
