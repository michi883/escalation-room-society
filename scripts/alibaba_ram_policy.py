"""Attach the minimum Alibaba Cloud RAM policy needed for FC deployment.

Uses Alibaba Cloud RPC/OpenAPI signing directly so this repo does not require a
separate aliyun CLI install. Reads credentials from .env or the environment.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import sys
import uuid
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
FC_POLICY_NAME = "AliyunFCFullAccess"


class OpenApiError(RuntimeError):
    def __init__(self, data: dict[str, Any]) -> None:
        self.data = data
        super().__init__(data.get("Message", "Alibaba Cloud OpenAPI error"))

    @property
    def code(self) -> str:
        return str(self.data.get("Code", "Unknown"))

    @property
    def request_id(self) -> str:
        return str(self.data.get("RequestId", ""))


def _read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    env_path = ROOT / ".env"
    if env_path.exists():
        for raw in env_path.read_text(encoding="utf-8").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    return {**values, **os.environ}


def _percent_encode(value: str) -> str:
    return quote(value, safe="~-_.")


def _sign(params: dict[str, str], secret: str) -> str:
    canonical = "&".join(
        f"{_percent_encode(k)}={_percent_encode(params[k])}" for k in sorted(params)
    )
    string_to_sign = "GET&%2F&" + _percent_encode(canonical)
    digest = hmac.new(
        (secret + "&").encode("utf-8"),
        string_to_sign.encode("utf-8"),
        hashlib.sha1,
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def _request(
    *,
    endpoint: str,
    version: str,
    action: str,
    params: dict[str, str] | None = None,
) -> dict[str, Any]:
    env = _read_env()
    access_key_id = env.get("ALIBABA_CLOUD_ACCESS_KEY_ID")
    access_key_secret = env.get("ALIBABA_CLOUD_ACCESS_KEY_SECRET")
    if not access_key_id or not access_key_secret:
        raise SystemExit(
            "ALIBABA_CLOUD_ACCESS_KEY_ID and ALIBABA_CLOUD_ACCESS_KEY_SECRET are required"
        )

    query = {
        "Action": action,
        "Version": version,
        "Format": "JSON",
        "AccessKeyId": access_key_id,
        "SignatureMethod": "HMAC-SHA1",
        "SignatureVersion": "1.0",
        "SignatureNonce": str(uuid.uuid4()),
        "Timestamp": dt.datetime.now(dt.timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z"),
    }
    if params:
        query.update(params)
    query["Signature"] = _sign(query, access_key_secret)

    url = f"https://{endpoint}/?{urlencode(query)}"
    req = Request(url, headers={"User-Agent": "escalation-room-society-deploy"})
    with urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _openapi(
    *,
    endpoint: str,
    version: str,
    action: str,
    params: dict[str, str] | None = None,
) -> dict[str, Any]:
    try:
        return _request(endpoint=endpoint, version=version, action=action, params=params)
    except Exception as exc:
        # urllib wraps OpenAPI errors as HTTPError; expose the JSON body when present.
        body = getattr(exc, "read", lambda: b"")()
        if body:
            try:
                data = json.loads(body.decode("utf-8"))
            except Exception:
                data = {"Message": body.decode("utf-8", errors="replace")}
            raise OpenApiError(data) from None
        raise


def caller_identity() -> dict[str, Any]:
    return _openapi(
        endpoint="sts.aliyuncs.com",
        version="2015-04-01",
        action="GetCallerIdentity",
    )


def _username_from_identity(identity: dict[str, Any]) -> str:
    arn = identity.get("Arn", "")
    if ":user/" not in arn:
        raise RuntimeError(
            "The access key is not a RAM user key, or STS did not return a user ARN: "
            + (arn or "<missing Arn>")
        )
    return arn.rsplit(":user/", 1)[1]


def list_user_policies(username: str) -> dict[str, Any]:
    return _openapi(
        endpoint="ram.aliyuncs.com",
        version="2015-05-01",
        action="ListPoliciesForUser",
        params={"UserName": username},
    )


def attach_policy(username: str) -> dict[str, Any]:
    return _openapi(
        endpoint="ram.aliyuncs.com",
        version="2015-05-01",
        action="AttachPolicyToUser",
        params={
            "UserName": username,
            "PolicyType": "System",
            "PolicyName": FC_POLICY_NAME,
        },
    )


def _has_fc_policy(policies: dict[str, Any]) -> bool:
    items = policies.get("Policies", {}).get("Policy", [])
    if isinstance(items, dict):
        items = [items]
    return any(item.get("PolicyName") == FC_POLICY_NAME for item in items)


def main(argv: list[str]) -> int:
    command = argv[1] if len(argv) > 1 else "status"
    identity = caller_identity()
    username = _username_from_identity(identity)
    print(f"AccountId: {identity.get('AccountId')}")
    print(f"Principal: {identity.get('Arn')}")
    print(f"RAM user: {username}")

    try:
        policies = list_user_policies(username)
    except OpenApiError as exc:
        print(
            f"Could not list attached policies: {exc.code} "
            f"(request {exc.request_id})"
        )
        policies = {}
    else:
        if _has_fc_policy(policies):
            print(f"{FC_POLICY_NAME}: already attached")
            return 0
        print(f"{FC_POLICY_NAME}: not attached")

    if command in {"attach", "fix"}:
        try:
            attach_policy(username)
        except OpenApiError as exc:
            print(
                f"Could not attach {FC_POLICY_NAME}: {exc.code} "
                f"(request {exc.request_id})"
            )
            print(exc.data.get("Message", ""))
            return 1
        else:
            print(f"{FC_POLICY_NAME}: attached")
            return 0

    print("Run with 'attach' to attach the policy.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
