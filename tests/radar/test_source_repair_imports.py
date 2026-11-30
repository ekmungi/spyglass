"""Each module of the source repair imports on its own, in a fresh interpreter, whatever is imported first."""

import subprocess
import sys

import pytest

MODULES = ("spyglass_service.radar.source_test", "spyglass_service.radar.source_fixes",
           "spyglass_service.radar.source_address", "spyglass_service.radar.api.following",
           "spyglass_service.radar.api.source_repair", "spyglass_service.radar.actions.repair_actions")


@pytest.mark.parametrize("module", MODULES)
def test_the_module_imports_first(module) -> None:
    done = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
