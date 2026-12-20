#!/usr/bin/env python3
"""Compatibility entry point for bin/vigilia-validate-run-metadata."""

from pathlib import Path
from runpy import run_path

_implementation = Path(__file__).resolve().parents[1] / "bin/vigilia-validate-run-metadata"

if __name__ == "__main__":
    run_path(str(_implementation), run_name="__main__")
else:
    # Existing CI consumers also load this file as a Python module. Export
    # the original implementation's API without copying its algorithms.
    globals().update({name: value for name, value in run_path(str(_implementation)).items()
                      if not name.startswith("__")})
