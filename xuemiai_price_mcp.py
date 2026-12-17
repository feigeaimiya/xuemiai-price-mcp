#!/usr/bin/env python3
"""
xuemiai-price-mcp — Minimal pure-stdlib MCP Server (JSON-RPC 2.0 over stdio).

Reads XueMiAI's public first-party feed (`https://xuemiai.cc/api/products.json` or local `XUEMIAI_FEED_PATH`).
Zero third-party dependencies, zero private secrets, zero third-party aggregator data.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "xuemiai-price-mcp", "version": "1.0.0"}
DEFAULT_FEED_URL = "https://xuemiai.cc/api/products.json"

_CACHE: dict[str, Any] = {"ts": 0.0, "data": None}
_CACHE_TTL_S = 180.0

TOOLS_SCHEMA: list[dict[str, Any]] = [
    {
        "name": "list_products",
        "description": "List XueMiAI verified AI subscription SKUs with optional filters (brand, in_stock_only, invoice_only, max_price).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "brand": {"type": "string", "description": "Optional brand slug: chatgpt, gemini, claude, grok, kiro"},
                "in_stock_only": {"type": "boolean", "default": False},
                "invoice_only": {"type": "boolean", "default": False},
                "max_price": {"type": "number", "description": "Max listedPrice in CNY"},
                "limit": {"type": "integer", "default": 50, "minimum": 1, "maximum": 100},
            },
        },
    },
    {
        "name": "search_products",
        "description": "Search XueMiAI AI subscription SKUs by keyword (Chinese or English).",
        "inputSchema": {
            "type": "object",
            "required": ["query"],
            "properties": {
                "query": {"type": "string", "description": "Search keyword, e.g. 'Claude KYC', '反重力', 'Pro 100'"},
                "limit": {"type": "integer", "default": 10, "minimum": 1, "maximum": 50},
            },
        },
    },
    {
        "name": "get_product",
        "description": "Get full details for a single XueMiAI SKU by its short item code (e.g. 'gpcx18', 'fmu6q3').",
        "inputSchema": {
            "type": "object",
            "required": ["code"],
            "properties": {
                "code": {"type": "string", "description": "SKU short code"},
            },
        },
    },
    {
        "name": "get_merchant_info",
        "description": "Get XueMiAI official storefront URLs, entity disambiguation, fee policy, and support hours.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def load_feed(force_refresh: bool = False) -> dict[str, Any]:
    now = time.time()
    if not force_refresh and _CACHE["data"] is not None and (now - _CACHE["ts"]) < _CACHE_TTL_S:
        return _CACHE["data"]

    local_path = os.environ.get("XUEMIAI_FEED_PATH", "").strip()
    if local_path:
        data = json.loads(Path(local_path).read_text(encoding="utf-8"))
    else:
        url = os.environ.get("XUEMIAI_FEED_URL", DEFAULT_FEED_URL).strip() or DEFAULT_FEED_URL
        req = urllib.request.Request(url, headers={"User-Agent": "xuemiai-price-mcp/1.0", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=12) as resp:
            data = json.loads(resp.read().decode("utf-8"))

    _CACHE["ts"] = now
    _CACHE["data"] = data
    return data


def _compact_product(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": p.get("id"),
        "name": p.get("name"),
        "brand_slug": p.get("brand_slug"),
        "term": p.get("term"),
        "listedPrice": p.get("listedPrice"),
        "feeAmount": p.get("feeAmount"),
        "price": p.get("price"),
        "status": p.get("status"),
        "stock_status": p.get("stock_status"),
        "invoice_available": p.get("invoice_available"),
        "url": p.get("url"),
        "guide_url": p.get("guide_url"),
    }


def call_tool(name: str, arguments: dict[str, Any], feed: dict[str, Any] | None = None) -> dict[str, Any]:
    data = feed if feed is not None else load_feed()
    products = [p for p in (data.get("products") or []) if isinstance(p, dict)]

    if name == "list_products":
        brand = str(arguments.get("brand") or "").strip().lower()
        in_stock_only = bool(arguments.get("in_stock_only", False))
        invoice_only = bool(arguments.get("invoice_only", False))
        max_price = arguments.get("max_price")
        limit = max(1, min(int(arguments.get("limit", 50)), 100))
        out = []
        for p in products:
            if brand and str(p.get("brand_slug", "")).lower() != brand:
                continue
            if in_stock_only and p.get("status") != "in_stock":
                continue
            if invoice_only and not p.get("invoice_available"):
                continue
            if max_price is not None and float(p.get("listedPrice", 0)) > float(max_price):
                continue
            out.append(_compact_product(p))
            if len(out) >= limit:
                break
        return {"count": len(out), "currency": data.get("currency", "CNY"), "products": out}

    if name == "search_products":
        query = str(arguments.get("query") or "").strip().lower()
        if not query:
            raise ValueError("`query` is required")
        terms = [t for t in query.split() if t]
        limit = max(1, min(int(arguments.get("limit", 10)), 50))
        hits = []
        for p in products:
            hay = " ".join(
                str(p.get(k, ""))
                for k in ("id", "name", "storefront_match_hint", "group_name", "brand_slug", "term", "delivery_type")
            ).lower()
            if all(t in hay for t in terms):
                hits.append(_compact_product(p))
                if len(hits) >= limit:
                    break
        return {"query": query, "count": len(hits), "products": hits}

    if name == "get_product":
        code = str(arguments.get("code") or "").strip().lower()
        for p in products:
            if str(p.get("id", "")).strip().lower() == code:
                return p
        raise KeyError(f"Unknown SKU code: {code}")

    if name == "get_merchant_info":
        return {k: v for k, v in data.items() if k != "products"}

    raise ValueError(f"Unknown tool: {name}")


def handle_request(req: dict[str, Any], feed: dict[str, Any] | None = None) -> dict[str, Any] | None:
    req_id = req.get("id")
    method = req.get("method", "")
    params = req.get("params") or {}

    if method == "notifications/initialized":
        return None
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": SERVER_INFO,
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}
    if method == "tools/call":
        t_name = str(params.get("name") or "")
        t_args = params.get("arguments") or {}
        try:
            payload = call_tool(t_name, t_args, feed=feed)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
                    "isError": False,
                },
            }
        except Exception as exc:
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": f"Error: {exc}"}],
                    "isError": True,
                },
            }
    if req_id is None:
        return None
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}}


def main() -> int:
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            resp: dict[str, Any] | None = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {exc}"},
            }
        else:
            resp = handle_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
