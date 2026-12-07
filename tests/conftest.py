import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

# The plugin runs from its root directory, so the tests do the same.
sys.path.insert(0, str(ROOT))
os.chdir(ROOT)

USDC = "0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913"
PAY_TO = "0x5f2dAbA9EA8B95d86195412A24F3Ab0168791696"


class FakeResponse:
    def __init__(self, status_code, body=None, headers=None):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        self.content = json.dumps(body).encode() if body is not None else b""

    def json(self):
        if self._body is None:
            raise ValueError("not JSON")
        return self._body


class FakeHTTP:
    """Replaces requests.post. It records each call and returns queued responses."""

    def __init__(self):
        self.calls = []
        self.responses = []

    def reply(self, body, status_code=200):
        self.responses.append(FakeResponse(status_code, body))

    def raise_error(self, error):
        self.responses.append(error)

    def __call__(self, url, json=None, headers=None, timeout=None, allow_redirects=True):
        self.calls.append(
            {"url": url, "json": json, "headers": headers, "timeout": timeout, "allow_redirects": allow_redirects}
        )
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


@pytest.fixture
def http(monkeypatch):
    import qstate_api

    fake = FakeHTTP()
    monkeypatch.setattr(qstate_api.requests, "post", fake)
    return fake


def run_tool(tool_cls, params, credentials=None):
    return list(tool_cls.from_credentials(credentials or {}).invoke(params))


def texts(messages):
    return [m.message.text for m in messages if m.type.value == "text"]


def jsons(messages):
    return [m.message.json_object for m in messages if m.type.value == "json"]
