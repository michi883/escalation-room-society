import os

# Tests must never hit the network or spend Qwen credits.
os.environ.setdefault("MOCK_MODE", "1")
os.environ.setdefault("STEP_DELAY", "0")
