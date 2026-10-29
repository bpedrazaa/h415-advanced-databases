"""Makes the packages of the repository (bench, dblp, analysis) importable."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
