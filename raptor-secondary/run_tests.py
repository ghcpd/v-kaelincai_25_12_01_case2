import json
import os
import sys
from datetime import datetime

import pytest

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_DIR = os.path.join(ROOT_DIR, "logs")
RESULTS_DIR = os.path.join(ROOT_DIR, "results")
LOG_FILE = os.path.join(LOG_DIR, "log_post.txt")
RESULTS_FILE = os.path.join(RESULTS_DIR, "results_post.json")


def main() -> int:
    os.makedirs(LOG_DIR, exist_ok=True)
    os.makedirs(RESULTS_DIR, exist_ok=True)
    # Run pytest
    code = pytest.main(["-q", os.path.join(ROOT_DIR, "tests")])
    # Write results metadata
    results = {
        "exit_code": code,
        "log_file": os.path.relpath(LOG_FILE, ROOT_DIR),
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    with open(RESULTS_FILE, "w", encoding="utf-8") as f:
        json.dump(results, f)
    return code


if __name__ == "__main__":
    sys.exit(main())
