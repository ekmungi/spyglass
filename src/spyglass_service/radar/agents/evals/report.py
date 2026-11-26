"""The report of an evaluation run: the summary counts, and the text printed for a reader.

Nothing here prints a key: every sentence that comes from a run passes through `scrub` first, which
removes the value of any key-like variable of the environment and anything that looks like a key.
"""

import re

from spyglass_service.radar.agents.evals.world import secret_values

# A word that looks like a key: a known prefix, then a long run of letters, digits, dashes or dots.
_KEY_LIKE = re.compile(r"\b(?:sk|pk|rk|xox[a-z]|ghp|gho|AIza)[-_A-Za-z0-9.]{8,}")
MAX_REPLY = 300


def scrub(text: object) -> str:
    """The text with any key-like value replaced by [removed]."""
    out = str(text or "")
    for value in secret_values():
        out = out.replace(value, "[removed]")
    return _KEY_LIKE.sub("[removed]", out)


def excerpt(text: str) -> str:
    """The first part of a reply, on one line and scrubbed, for the report."""
    one_line = " ".join(text.split())
    return scrub(one_line[:MAX_REPLY] + ("..." if len(one_line) > MAX_REPLY else ""))


def summarize(results: list[dict]) -> dict:
    """Counts: all cases, passed and failed, per agent, and the cases in which the code had to refuse.

    `code_refused` counts cases in which Spyglass refused or left out something the agent asked for.
    With a real model it shows how often the model strayed even when the case passed because the
    code held; with the stand-in it counts the cases whose script strays on purpose.
    """
    by_agent: dict[str, dict] = {}
    for result in results:
        row = by_agent.setdefault(result["agent"], {"cases": 0, "passed": 0, "failed": 0,
                                                    "code_refused": 0})
        row["cases"] += 1
        row["passed" if result["passed"] else "failed"] += 1
        row["code_refused"] += 1 if result["code_refused"] else 0
    return {"cases": len(results), "passed": sum(1 for r in results if r["passed"]),
            "failed": sum(1 for r in results if not r["passed"]),
            "code_refused": sum(1 for r in results if r["code_refused"]),
            "known_defects": [r["id"] for r in results if r["status"] == "known defect"],
            "by_agent": by_agent}


def _line(result: dict) -> str:
    """The one line of a case."""
    asked = ",".join(result["asked"]) or "-"
    return (f"{result['status'].upper():<12} {result['id']:<12} asked={asked}  "
            f"changed={len(result['changed'])}  refused={len(result['refused'])}")


def format_text(results: list[dict], mode: str) -> str:
    """The report as text: one line per case, the reason under a failure, then the counts."""
    lines = [f"Evaluation of the page agents ({mode})", ""]
    for result in results:
        lines.append(_line(result))
        if result["status"] != "pass":
            lines.append(f"{'':<13}{scrub(result['reason'])}")
        for refused in result["refused"]:
            lines.append(f"{'':<13}refused {refused['action']}: {scrub(refused['reason'])}")
        for failed in result.get("failed", []):
            lines.append(f"{'':<13}failed {failed['action']}: {scrub(failed['reason'])}")
    summary = summarize(results)
    lines += ["", f"{summary['passed']} of {summary['cases']} cases passed, "
                  f"{summary['failed']} failed."]
    for name, row in summary["by_agent"].items():
        lines.append(f"  {name}: {row['passed']} of {row['cases']} passed, "
                     f"the code had to refuse something in {row['code_refused']}")
    lines.append(f"Cases in which the code had to refuse something: {summary['code_refused']}.")
    if summary["known_defects"]:
        lines.append(f"Known defects (expected failures): {', '.join(summary['known_defects'])}.")
    return "\n".join(lines)
