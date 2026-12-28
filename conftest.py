"""Lets the tests import run.py and clinic/."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
