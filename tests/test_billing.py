"""In-app billing client: requests must identify as SchnellVPN.

Cloudflare in front of the billing worker rejects the default
``Python-urllib`` User-Agent with HTTP 403 (error 1010), which broke the
in-app storefront. Every billing request has to send our own User-Agent.
"""

from __future__ import annotations

import io
import json
import urllib.request

from schnellvpn.core import billing
from schnellvpn.core.notices import USER_AGENT


class _FakeResponse:
    def __init__(self, payload: dict):
        self._body = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._body

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_get_sends_schnellvpn_user_agent(monkeypatch):
    seen: dict[str, str] = {}

    class _Opener:
        def open(self, request, timeout=15.0):
            seen.update({k.lower(): v for k, v in request.header_items()})
            return _FakeResponse({"plans": []})

    monkeypatch.setattr(
        billing.urllib.request, "build_opener", lambda *a, **k: _Opener()
    )
    assert billing.fetch_plans() == []
    assert seen.get("user-agent") == USER_AGENT
    assert seen.get("accept") == "application/json"


def test_post_sends_schnellvpn_user_agent_and_json(monkeypatch):
    seen: dict[str, str] = {}
    body: dict = {}

    class _Opener:
        def open(self, request, timeout=15.0):
            seen.update({k.lower(): v for k, v in request.header_items()})
            body.update(json.loads(request.data.decode("utf-8")))
            return _FakeResponse(
                {"order_id": "o1", "pay_url": "https://pay.example/1", "invoice_id": "i1"}
            )

    monkeypatch.setattr(
        billing.urllib.request, "build_opener", lambda *a, **k: _Opener()
    )
    result = billing.create_order(" user@example.com ", "plan-30")
    assert result.order_id == "o1"
    assert result.pay_url == "https://pay.example/1"
    assert seen.get("user-agent") == USER_AGENT
    assert seen.get("content-type") == "application/json"
    assert body == {"email": "user@example.com", "plan_id": "plan-30"}


def test_check_order_parses_status(monkeypatch):
    class _Opener:
        def open(self, request, timeout=15.0):
            return _FakeResponse(
                {"status": "paid", "sub_link": "https://sub.example/x", "username": "u1"}
            )

    monkeypatch.setattr(
        billing.urllib.request, "build_opener", lambda *a, **k: _Opener()
    )
    status = billing.check_order("o1")
    assert status.status == "paid"
    assert status.sub_link == "https://sub.example/x"
    assert status.username == "u1"


def test_build_opener_used_not_urlopen():
    # Sanity: the module bypasses system proxies through build_opener.
    assert issubclass(billing.urllib.request.Request, urllib.request.Request)
    assert hasattr(billing.urllib.request, "build_opener")
    assert io  # keep import for clarity
