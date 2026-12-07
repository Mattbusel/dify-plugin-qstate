"""Calls to the qstate notary and swap API and conversion of its answers to tool output.

The provider and the tools share this module. A tool file must hold only one Tool
subclass, so the shared code lives here and not in tools/.

Every tool is free to call and needs no key. The plugin holds no wallet and never
signs or sends anything: a swap quote comes back with an unsigned transaction that the
user's own wallet signs outside Dify.
"""

from __future__ import annotations

import json
import re
from collections.abc import Generator
from typing import Any

import requests

API_BASE = "https://qstate.tensorust.com"
VERIFY_URL = f"{API_BASE}/api/verify"
SWAP_QUOTE_URL = f"{API_BASE}/api/swap/quote"
SWAP_RECEIPT_URL = f"{API_BASE}/api/swap/receipt"

USER_AGENT = "qstate-dify-plugin/0.0.1"
TIMEOUT = 60
MAX_TEXT = 30000

CHAINS = ("ethereum", "base", "arbitrum", "optimism", "polygon", "bsc", "avalanche", "linea", "bitcoin", "solana")
SOURCES = ("best", "0x", "kyberswap", "velora", "cow", "jupiter", "relay", "lifi", "debridge", "thorchain")

INTEGER_RE = re.compile(r"^[0-9]{1,78}$")
ADDRESS_RE = re.compile(r"^[A-Za-z0-9:._\-]{20,128}$")
TX_RE = re.compile(r"^[A-Za-z0-9]{32,132}$")
QUOTE_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{4,80}$")


class ApiError(Exception):
    """An error message that is safe to show to the user and to the model."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------


def text_param(params: dict, name: str, label: str, required: bool = True, limit: int = 200) -> str | None:
    """A trimmed string parameter, checked for presence and length."""
    value = params.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(f"{label} is required.")
        return None
    value = str(value).strip()
    if len(value) > limit:
        raise ApiError(f"{label} must be at most {limit} characters.")
    return value


def json_param(params: dict, name: str, label: str, required: bool = True) -> Any:
    """A JSON object parameter (a dict, or a string holding a JSON object)."""
    value = params.get(name)
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ApiError(f"{label} is required.")
        return None
    if isinstance(value, str):
        if len(value) > 400000:
            raise ApiError(f"{label} is too large.")
        try:
            value = json.loads(value)
        except ValueError:
            raise ApiError(f"{label} must be JSON.") from None
    if not isinstance(value, dict):
        raise ApiError(f"{label} must be a JSON object.")
    return value


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


HEADERS = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": USER_AGENT}


def _post(url: str, body: dict) -> requests.Response:
    try:
        return requests.post(url, json=body, headers=HEADERS, timeout=TIMEOUT, allow_redirects=False)
    except requests.Timeout:
        raise ApiError("qstate did not answer in time. Try again.") from None
    except requests.RequestException:
        raise ApiError("Could not connect to qstate.tensorust.com. Check the network.") from None


def _json(response: requests.Response) -> Any:
    try:
        return response.json()
    except ValueError:
        raise ApiError(f"qstate error {response.status_code}: the answer is not JSON.") from None


def free_post(url: str, body: dict) -> dict:
    return _answer(_post(url, body))


def _answer(response: requests.Response) -> dict:
    status = response.status_code
    if status == 429:
        raise ApiError("qstate error 429: rate limit reached. Try again soon.")
    data = _json(response)
    if status >= 400 and not (isinstance(data, dict) and "valid" in data):
        message = data.get("error") if isinstance(data, dict) else None
        raise ApiError(f"qstate error {status}: {str(message or 'the request failed')[:300]}")
    if not isinstance(data, dict):
        raise ApiError("qstate sent an unexpected answer.")
    return data


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------


def as_text(data: Any) -> str:
    text = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, indent=2)
    return text if len(text) <= MAX_TEXT else text[:MAX_TEXT] + "\n... (cut)"


def respond(tool, data: dict) -> Generator:
    """A text message for agents, then a JSON message for workflow variables."""
    yield tool.create_text_message(as_text(data))
    yield tool.create_json_message(data)


def run(tool, call) -> Generator:
    """Run call() and yield its answer, or a readable error."""
    try:
        data = call()
    except ApiError as error:
        yield tool.create_text_message(str(error))
        return
    yield from respond(tool, data)


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


def verify_receipt(params: dict) -> dict:
    """Check both signatures of a receipt (and a batch item's Merkle proof). Free."""
    body = {"receipt": json_param(params, "receipt", "Receipt")}
    item = json_param(params, "item", "Item", required=False)
    if item is not None:
        body["item"] = item
    return free_post(VERIFY_URL, body)


def swap_quote(params: dict) -> dict:
    """A swap quote and an unsigned transaction for the taker's own wallet. Free; includes a 0.85% fee."""
    chain = (text_param(params, "chain", "Chain", limit=20) or "").lower()
    if chain not in CHAINS:
        raise ApiError(f"Chain must be one of: {', '.join(CHAINS)}.")
    body: dict[str, Any] = {"chain": chain}
    for name, label in (("sell_token", "Sell token"), ("buy_token", "Buy token"), ("taker", "Taker")):
        value = text_param(params, name, label, limit=128)
        if not ADDRESS_RE.match(value) and value.lower() not in ("native", "sol", "btc", "eth"):
            raise ApiError(f"{label} must be a token or wallet address (or native).")
        body[name] = value
    amount = text_param(params, "sell_amount", "Sell amount", limit=78)
    if not INTEGER_RE.match(amount) or int(amount) == 0:
        raise ApiError("Sell amount is a whole number of the token's base units (1000000 = 1 USDC).")
    body["sell_amount"] = amount
    dest = text_param(params, "dest_chain", "Destination chain", required=False, limit=20)
    if dest:
        if dest.lower() not in CHAINS:
            raise ApiError(f"Destination chain must be one of: {', '.join(CHAINS)}.")
        body["dest_chain"] = dest.lower()
    recipient = text_param(params, "recipient", "Recipient", required=False, limit=128)
    if recipient:
        if not ADDRESS_RE.match(recipient):
            raise ApiError("Recipient must be a wallet address.")
        body["recipient"] = recipient
    slippage = params.get("slippage_bps")
    if slippage not in (None, ""):
        try:
            slippage = int(slippage)
        except (TypeError, ValueError):
            raise ApiError("Slippage is a whole number of basis points (50 = 0.5%).") from None
        if not 1 <= slippage <= 1000:
            raise ApiError("Slippage must be between 1 and 1000 basis points.")
        body["slippage_bps"] = slippage
    source = (text_param(params, "source", "Source", required=False, limit=20) or "best").lower()
    if source not in SOURCES:
        raise ApiError(f"Source must be one of: {', '.join(SOURCES)}.")
    if source != "best":
        body["source"] = source
    return free_post(SWAP_QUOTE_URL, body)


def swap_receipt(params: dict) -> dict:
    """A free post-quantum notary receipt for a swap that was executed from a qstate quote."""
    chain = (text_param(params, "chain", "Chain", limit=20) or "").lower()
    if chain not in CHAINS:
        raise ApiError(f"Chain must be one of: {', '.join(CHAINS)}.")
    body: dict[str, Any] = {"chain": chain}
    reference = text_param(params, "tx_hash", "Transaction hash or order id", limit=132)
    if not TX_RE.match(reference.removeprefix("0x")):
        raise ApiError("Transaction hash or order id must be the hash, Solana signature or CoW order uid of the swap.")
    if chain == "solana":
        body["signature"] = reference
    else:
        reference = "0x" + reference.removeprefix("0x").lower()
        body["order_uid" if len(reference) > 66 else "tx_hash"] = reference
    quote_id = text_param(params, "quote_id", "Quote id", required=False, limit=80)
    if quote_id:
        if not QUOTE_ID_RE.match(quote_id):
            raise ApiError("Quote id is the quote_id from Swap Quote.")
        body["quote_id"] = quote_id
    return free_post(SWAP_RECEIPT_URL, body)
