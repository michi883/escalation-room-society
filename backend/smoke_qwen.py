"""Live smoke test for the Qwen client against Alibaba Cloud Model Studio.

Run:  python -m backend.smoke_qwen
Requires QWEN_API_KEY (or DASHSCOPE_API_KEY) in the environment / .env.
This is the "backend demonstrably runs on Alibaba Cloud (Qwen)" proof.
"""

from __future__ import annotations

import os
import sys

from .qwen_client import _get_api_key, qwen


def main() -> int:
    if not _get_api_key():
        print("No QWEN_API_KEY / DASHSCOPE_API_KEY found — cannot run live smoke test.")
        return 1

    # Force a real call regardless of the ambient MOCK_MODE.
    os.environ["MOCK_MODE"] = "0"
    print(f"Mode: {qwen.mode()}")
    print(f"Model: {qwen.model}")

    reply = qwen.chat(
        system="You are a health-directory verification assistant. Be concise.",
        user=(
            "In one sentence, confirm you are running and name the cloud/model "
            "serving this request."
        ),
        mock_key="smoke",
    )
    print("\nQwen reply:\n" + reply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
