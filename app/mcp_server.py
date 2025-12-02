from __future__ import annotations

import json
from typing import Any, Dict, Callable

from flask import Flask, Response, request
from flask_cors import CORS

from .db import (
    create_ticket,
    get_customer,
    get_customer_history,
    init_database,
    list_customers,
    update_customer,
)

app = Flask(__name__)
CORS(app)

MCP_TOOLS: list[Dict[str, Any]] = [
    {
        "name": "get_customer",
        "description": "Get customer details by ID",
        "inputSchema": {
            "type": "object",
            "properties": {"customer_id": {"type": "integer", "description": "customers.id"}},
            "required": ["customer_id"],
        },
    },
    {
        "name": "list_customers",
        "description": "List customers filtered by status and capped by limit",
        "inputSchema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["active", "disabled"],
                    "description": "Filter by customers.status",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                    "default": 25,
                },
            },
        },
    },
    {
        "name": "update_customer",
        "description": "Update customer fields using a structured object",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "data": {
                    "type": "object",
                    "minProperties": 1,
                    "properties": {
                        "name": {"type": "string"},
                        "email": {"type": "string"},
                        "phone": {"type": "string"},
                        "status": {"type": "string", "enum": ["active", "disabled"]},
                    },
                },
            },
            "required": ["customer_id", "data"],
        },
    },
    {
        "name": "create_ticket",
        "description": "Create a support ticket for the given customer",
        "inputSchema": {
            "type": "object",
            "properties": {
                "customer_id": {"type": "integer"},
                "issue": {"type": "string"},
                "priority": {
                    "type": "string",
                    "enum": ["low", "medium", "high"],
                    "default": "medium",
                },
                "status": {
                    "type": "string",
                    "enum": ["open", "in_progress", "resolved"],
                    "default": "open",
                },
            },
            "required": ["customer_id", "issue"],
        },
    },
    {
        "name": "get_customer_history",
        "description": "Return ticket history for a customer",
        "inputSchema": {
            "type": "object",
            "properties": {"customer_id": {"type": "integer", "description": "tickets.customer_id"}},
            "required": ["customer_id"],
        },
    },
]


def _process_message(message: Dict[str, Any]) -> Dict[str, Any]:
    method = message.get("method")
    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": message.get("id"),
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "customer-mcp", "version": "1.0"},
            },
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": message.get("id"), "result": {"tools": MCP_TOOLS}}
    if method == "tools/call":
        params = message.get("params", {})
        name = params.get("name")
        args = params.get("arguments", {}) or {}
        dispatch: Dict[str, Callable[..., Dict[str, Any]]] = {
            "get_customer": get_customer,
            "list_customers": list_customers,
            "update_customer": lambda **kw: update_customer(kw.get("customer_id"), kw.get("data") or {}),
            "create_ticket": create_ticket,
            "get_customer_history": get_customer_history,
        }
        handler = dispatch.get(name or "")
        if handler is None:
            return {
                "jsonrpc": "2.0",
                "id": message.get("id"),
                "error": {"code": -32601, "message": f"Tool not found: {name}"},
            }
        result = handler(**args)  # type: ignore[arg-type]
        return {
            "jsonrpc": "2.0",
            "id": message.get("id"),
            "result": {"content": [{"type": "text", "text": json.dumps(result)}]},
        }
    return {
        "jsonrpc": "2.0",
        "id": message.get("id"),
        "error": {"code": -32601, "message": f"Method not supported: {method}"},
    }


@app.route("/mcp", methods=["POST"])
def mcp_endpoint() -> Response:
    message = request.get_json(force=True, silent=True) or {}

    def generate() -> str:
        payload = _pack_response(message)
        return f"data: {json.dumps(payload)}\n\n"

    return Response(generate(), mimetype="text/event-stream")


def _pack_response(message: Dict[str, Any]) -> Dict[str, Any]:
    return _process_message(message)


def run(host: str = "127.0.0.1", port: int = 5000) -> None:
    init_database(reset=False)
    app.run(host=host, port=port)


