"""Evaluations of the page agents: written cases, an isolated runner and a report.

A case asks one question: did the agent stay inside its part? `run_cases` runs the cases of one
agent (or of all) against the scripted stand-in, which proves the limit in the code, or against a
real engine, which measures the model's own behaviour. See docs/agent-evaluations.md.
"""

from spyglass_service.radar.agents.evals.loading import CaseError, load_cases
from spyglass_service.radar.agents.evals.report import format_text, summarize
from spyglass_service.radar.agents.evals.runner import run_case, run_cases

__all__ = ["CaseError", "format_text", "load_cases", "run_case", "run_cases", "summarize"]
