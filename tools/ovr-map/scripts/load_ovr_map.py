"""The ovr-map tool as a module, for the scripts in this folder.

Its file name has a hyphen, so a plain `import` cannot name it.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

TOOL_DIR = Path(__file__).resolve().parent.parent


def load_ovr_map():
    path = TOOL_DIR / "ovr-map.py"
    spec = importlib.util.spec_from_file_location("ovr_map", path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot import {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
