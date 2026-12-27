"""Lets the tests import run.py, clinic/ and tests/sample_data.py."""
import sys
from pathlib import Path

sys.path[:0] = [str(Path(__file__).parent), str(Path(__file__).parent / "tests")]
