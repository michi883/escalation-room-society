"""Render a deploy-only Serverless Devs manifest with local secrets.

The checked-in s.yaml intentionally omits QWEN_API_KEY. This script reads .env,
injects the Qwen key into a temporary manifest, and rewrites source paths to
absolute paths so the temp file can live outside the repository.
"""

from __future__ import annotations

import os
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = Path("/private/tmp/escalation-room-society-s.yaml")


def _read_env(path: Path) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.exists():
        return values
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip("'\"")
    return values


def _yaml_quote(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


def render(out_path: Path = DEFAULT_OUT) -> Path:
    env = {**os.environ, **_read_env(ROOT / ".env")}
    qwen_key = env.get("QWEN_API_KEY") or env.get("DASHSCOPE_API_KEY")
    if not qwen_key:
        raise SystemExit("QWEN_API_KEY or DASHSCOPE_API_KEY is required in .env")

    region = env.get("ALIBABA_CLOUD_REGION", "us-west-1")
    text = (ROOT / "s.yaml").read_text(encoding="utf-8")
    text = re.sub(r"(\n\s+region: ).*", rf"\g<1>{region}", text, count=1)
    text = text.replace("path: ./", f"path: {ROOT}")
    text = text.replace("code: ./", f"code: {ROOT}")
    text = text.replace(
        "        QWEN_DECISION_MODEL: qwen-max\n",
        "        QWEN_DECISION_MODEL: qwen-max\n"
        f"        QWEN_API_KEY: {_yaml_quote(qwen_key)}\n"
        f"        DASHSCOPE_API_KEY: {_yaml_quote(qwen_key)}\n",
    )

    out_path.write_text(text, encoding="utf-8")
    out_path.chmod(0o600)
    return out_path


if __name__ == "__main__":
    print(render())
