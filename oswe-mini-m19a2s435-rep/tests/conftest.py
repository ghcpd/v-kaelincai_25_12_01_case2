import os
import sys

# Add src path to PYTHONPATH for imports
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "src")
if SRC not in sys.path:
    sys.path.insert(0, SRC)


# Ensure working directory is repo root
os.chdir(ROOT)
