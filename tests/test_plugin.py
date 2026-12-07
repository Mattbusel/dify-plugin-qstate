import ast
import json
from pathlib import Path

import pytest
import requests
import yaml
from conftest import PAY_TO, ROOT, USDC, jsons, run_tool, texts

from provider.qstate import QstateProvider
from tools.swap_quote import SwapQuoteTool
from tools.swap_receipt import SwapReceiptTool
from tools.verify_receipt import VerifyReceiptTool

RECEIPT = {"receipt_format": "qstate-notary/v1", "type": "single", "hash": "ab" * 32, "signature": "AQE="}
TOOLS = {
    "swap_quote": "SwapQuoteTool",
    "swap_receipt": "SwapReceiptTool",
    "verify_receipt": "VerifyReceiptTool",
}
TX = "0x" + "ab" * 32


# Provider


def test_the_provider_needs_no_settings(http):
    QstateProvider()._validate_credentials({})
    assert http.calls == []


# Verify Receipt


def test_verify_sends_the_receipt_and_item(http):
    http.reply({"valid": True, "signature": {"ml_dsa": True, "slh_dsa": True}})
    item = {"hash": "ab" * 32, "index": 0, "audit_path": []}
    messages = run_tool(VerifyReceiptTool, {"receipt": json.dumps(RECEIPT), "item": json.dumps(item)})
    assert http.calls[0]["url"] == "https://qstate.tensorust.com/api/verify"
    assert http.calls[0]["json"] == {"receipt": RECEIPT, "item": item}
    assert jsons(messages)[0]["valid"] is True


def test_an_invalid_receipt_is_a_result_not_an_error(http):
    http.reply({"valid": False, "signature": {"ml_dsa": False, "slh_dsa": False}}, status_code=400)
    messages = run_tool(VerifyReceiptTool, {"receipt": json.dumps(RECEIPT)})
    assert jsons(messages)[0]["valid"] is False


def test_verify_rejects_non_json(http):
    messages = run_tool(VerifyReceiptTool, {"receipt": "not json"})
    assert "must be JSON" in texts(messages)[0]
    assert http.calls == []


# Swap Quote


def test_swap_quote_sends_the_route_and_returns_the_fee(http):
    quote = {"fee": {"bps": 85, "recipient": PAY_TO}, "transaction": {"to": "0x1"}}
    http.reply(quote)
    params = {
        "chain": "base",
        "sell_token": "native",
        "buy_token": USDC,
        "sell_amount": "10000000000000000",
        "taker": "0x1111111111111111111111111111111111111111",
        "slippage_bps": 50,
        "source": "best",
    }
    messages = run_tool(SwapQuoteTool, params)
    assert http.calls[0]["url"] == "https://qstate.tensorust.com/api/swap/quote"
    assert http.calls[0]["json"] == {
        "chain": "base",
        "sell_token": "native",
        "buy_token": USDC,
        "sell_amount": "10000000000000000",
        "taker": "0x1111111111111111111111111111111111111111",
        "slippage_bps": 50,
    }
    assert jsons(messages) == [quote]


@pytest.mark.parametrize(
    "change, message",
    [
        ({"chain": "fantom"}, "Chain must be"),
        ({"sell_amount": "1.5"}, "base units"),
        ({"sell_amount": "0"}, "base units"),
        ({"taker": "bob"}, "Taker must be"),
        ({"slippage_bps": 5000}, "between 1 and 1000"),
        ({"source": "uniswap"}, "Source must be"),
        ({"dest_chain": "mars"}, "Destination chain"),
    ],
)
def test_bad_swap_inputs_are_rejected(http, change, message):
    params = {
        "chain": "base",
        "sell_token": "native",
        "buy_token": USDC,
        "sell_amount": "1000",
        "taker": "0x" + "1" * 40,
    }
    messages = run_tool(SwapQuoteTool, {**params, **change})
    assert message in texts(messages)[0]
    assert http.calls == []


def test_api_errors_become_readable_messages(http):
    http.reply({"error": "sell_token must be a 0x token address on Base"}, status_code=400)
    params = {"chain": "base", "sell_token": "ETH", "buy_token": USDC, "sell_amount": "1000", "taker": "0x" + "1" * 40}
    messages = run_tool(SwapQuoteTool, params)
    assert texts(messages) == ["qstate error 400: sell_token must be a 0x token address on Base"]


# Swap Receipt


def test_swap_receipt_sends_the_transaction_and_quote(http):
    http.reply({"receipt": RECEIPT, "swap": {"tx_hash": TX}})
    messages = run_tool(
        SwapReceiptTool, {"chain": "base", "tx_hash": TX[2:].upper(), "quote_id": "qs_83592152ded2a18b"}
    )
    assert http.calls[0]["url"] == "https://qstate.tensorust.com/api/swap/receipt"
    assert http.calls[0]["json"] == {"chain": "base", "tx_hash": TX, "quote_id": "qs_83592152ded2a18b"}
    assert jsons(messages)[0]["receipt"] == RECEIPT


def test_swap_receipt_routes_order_uids_and_solana_signatures(http):
    http.reply({})
    http.reply({})
    uid = "0x" + "cd" * 56
    run_tool(SwapReceiptTool, {"chain": "ethereum", "tx_hash": uid})
    signature = "5" * 88
    run_tool(SwapReceiptTool, {"chain": "solana", "tx_hash": signature})
    assert http.calls[0]["json"] == {"chain": "ethereum", "order_uid": uid}
    assert http.calls[1]["json"] == {"chain": "solana", "signature": signature}


def test_swap_receipt_failures_are_readable(http):
    http.reply({"error": "transaction reverted; no receipt for a failed swap"}, status_code=409)
    messages = run_tool(SwapReceiptTool, {"chain": "base", "tx_hash": TX})
    assert texts(messages) == ["qstate error 409: transaction reverted; no receipt for a failed swap"]
    messages = run_tool(SwapReceiptTool, {"chain": "base", "tx_hash": "nope"})
    assert "Transaction hash" in texts(messages)[0]
    messages = run_tool(SwapReceiptTool, {"chain": "base", "tx_hash": TX, "quote_id": "bad id!"})
    assert "Quote id" in texts(messages)[0]
    assert len(http.calls) == 1


def test_network_errors_have_a_clear_message(http):

    http.raise_error(requests.ConnectionError("boom"))
    messages = run_tool(SwapReceiptTool, {"chain": "base", "tx_hash": TX})
    assert "Could not connect" in texts(messages)[0]


# Package shape


def test_plugin_registers_provider_and_tools():
    from dify_plugin import DifyPluginEnv
    from dify_plugin.core.plugin_registration import PluginRegistration

    registration = PluginRegistration(DifyPluginEnv())
    assert registration.get_tool_provider_cls("qstate").__name__ == "QstateProvider"
    for tool, class_name in TOOLS.items():
        assert registration.get_tool_cls("qstate", tool).__name__ == class_name


def test_each_tool_file_has_one_tool_class():
    for path in Path(ROOT, "tools").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        assert len([n for n in tree.body if isinstance(n, ast.ClassDef)]) == 1, path.name


def test_manifest_provider_and_tools_agree():
    manifest = yaml.safe_load(Path(ROOT, "manifest.yaml").read_text(encoding="utf-8"))
    provider = yaml.safe_load(Path(ROOT, "provider/qstate.yaml").read_text(encoding="utf-8"))
    assert manifest["version"] == manifest["meta"]["version"]
    assert manifest["network"]["domains"] == ["qstate.tensorust.com"]
    assert manifest["author"] == provider["identity"]["author"]
    assert "credentials_for_provider" not in provider
    assert sorted(Path(p).stem for p in provider["tools"]) == sorted(TOOLS)
    for path in provider["tools"]:
        tool = yaml.safe_load(Path(ROOT, path).read_text(encoding="utf-8"))
        assert tool["identity"]["author"] == manifest["author"]
        assert Path(ROOT, tool["extra"]["python"]["source"]).is_file()
