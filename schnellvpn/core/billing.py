"""In-app subscription storefront client.

Talks to the Cloudflare billing worker: fetch plans, open a NOWPayments
invoice, poll the order until paid, then hand the subscription link back to
the caller for import.

Uses stdlib urllib only, and bypasses the system proxy on purpose: the
worker must be reachable even while the local tunnel owns the machine's
proxy settings.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .notices import USER_AGENT

BASE_URL = "https://schnellvpn-admin.a-z-exe.workers.dev"


@dataclass
class Plan:
    id: str
    name_fa: str
    name_en: str
    name_de: str
    days: int
    gb: int
    price_usdt: float
    price_toman: int

    def title(self, lang: str) -> str:
        if lang == "fa":
            return self.name_fa or self.name_en
        if lang == "de":
            return self.name_de or self.name_en
        return self.name_en

    def subtitle(self, lang: str) -> str:
        word = "روز" if lang == "fa" else ("Tage" if lang == "de" else "days")
        return f"{self.days} {word} · {self.gb} GB"


@dataclass
class OrderStatus:
    status: str  # "pending" | "paid" | "failed"
    sub_link: str = ""
    username: str = ""
    error: str = ""


def _no_proxy_post(url: str, payload: dict, timeout: float = 15.0) -> dict:
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": USER_AGENT,
        },
        method="POST",
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
    return json.loads(body) if body else {}


def _no_proxy_get(url: str, timeout: float = 15.0) -> dict:
    request = urllib.request.Request(
        url, headers={"Accept": "application/json", "User-Agent": USER_AGENT}
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", "replace")
    return json.loads(body) if body else {}


def fetch_plans(timeout: float = 15.0) -> list[Plan]:
    data = _no_proxy_get(f"{BASE_URL}/billing/plans", timeout=timeout)
    plans = []
    for row in data.get("plans", []):
        try:
            plans.append(
                Plan(
                    id=str(row["id"]),
                    name_fa=str(row.get("name_fa", "")),
                    name_en=str(row.get("name_en", "")),
                    name_de=str(row.get("name_de", "")),
                    days=int(row["days"]),
                    gb=int(row["gb"]),
                    price_usdt=float(row.get("price_usdt", 0)),
                    price_toman=int(row.get("price_toman", 0)),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return plans


@dataclass
class CheckoutResult:
    order_id: str
    pay_url: str
    invoice_id: str = ""


def create_order(email: str, plan_id: str, timeout: float = 30.0) -> CheckoutResult:
    data = _no_proxy_post(
        f"{BASE_URL}/billing/checkout",
        {"email": email.strip(), "plan_id": plan_id},
        timeout=timeout,
    )
    if "order_id" not in data or "pay_url" not in data:
        raise ValueError(data.get("error", "checkout failed"))
    return CheckoutResult(
        order_id=str(data["order_id"]),
        pay_url=str(data["pay_url"]),
        invoice_id=str(data.get("invoice_id", "")),
    )


def check_order(order_id: str, timeout: float = 20.0) -> OrderStatus:
    """Return the current status of an order.

    "paid" carries the fresh subscription link; the worker creates the panel
    user exactly once, so repeated polls are safe.
    """
    data = _no_proxy_get(f"{BASE_URL}/billing/status?id={order_id}", timeout=timeout)
    if "error" in data and "status" not in data:
        raise ValueError(str(data["error"]))
    return OrderStatus(
        status=str(data.get("status", "pending")),
        sub_link=str(data.get("sub_link", "")),
        username=str(data.get("username", "")),
        error=str(data.get("error", "")),
    )


def resume_order(order_id: str, timeout: float = 20.0) -> Optional[OrderStatus]:
    """Best-effort status check used when the dialog reopens."""
    try:
        return check_order(order_id, timeout=timeout)
    except (urllib.error.URLError, ValueError, OSError):
        return None
