import os
import sys

# Make the repo root importable so `import main` and `import app...` work.
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import pytest


@pytest.fixture(autouse=True)
def no_real_api_key(monkeypatch):
    """Keep a real key in the developer's environment out of the tests."""
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
