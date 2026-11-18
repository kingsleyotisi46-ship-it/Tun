"""Stateless Streamable HTTP MCP endpoint for the private ChatGPT admin plugin."""
import hmac
import json
import logging
import os

from django.http import HttpResponse, JsonResponse
from django.views.decorators.csrf import csrf_exempt

from . import admin_mcp as operations

logger = logging.getLogger("banking.admin_mcp")

TOOLS = [
    {"name":"search_customers","description":"Search customers by name, email, username, phone, or account number. Returns limited identifying details only.",
     "inputSchema":{"type":"object","properties":{"query":{"type":"string","minLength":3},"limit":{"type":"integer","minimum":1,"maximum":25}},"required":["query"]}},
    {"name":"get_customer_details","description":"View a customer's profile, account balances, masked account numbers, recent transaction summaries, and loan statuses. Never returns passwords or full card numbers.",
     "inputSchema":{"type":"object","properties":{"customer_id":{"type":"integer"}},"required":["customer_id"]}},
    {"name":"update_customer_profile","description":"Update first name, last name, email, or phone only. Ask the user to approve the exact proposed changes first. confirmation must be CONFIRM PROFILE UPDATE. Requires a reason.",
     "inputSchema":{"type":"object","properties":{"customer_id":{"type":"integer"},"reason":{"type":"string"},"confirmation":{"type":"string"},"first_name":{"type":"string"},"last_name":{"type":"string"},"email":{"type":"string"},"phone":{"type":"string"}},"required":["customer_id","reason","confirmation"]}},
    {"name":"update_customer_controls","description":"Change blocked, verified, or KYC status. Ask the user to approve the exact proposed changes first. confirmation must be CONFIRM CUSTOMER STATUS. Requires a reason.",
     "inputSchema":{"type":"object","properties":{"customer_id":{"type":"integer"},"reason":{"type":"string"},"confirmation":{"type":"string"},"is_blocked":{"type":"boolean"},"is_verified":{"type":"boolean"},"kyc_status":{"type":"string","enum":["not_started","pending","under_review","verified","rejected"]}},"required":["customer_id","reason","confirmation"]}},
    {"name":"credit_virtual_account","description":"Credit an existing USD virtual account, maximum 10,000.00 per call. Ask the user to confirm account, amount, source label, and reason first. confirmation must be CONFIRM VIRTUAL CREDIT. Requires a unique request_id; creates ledger transaction and notification atomically. This is not a real-money deposit.",
     "inputSchema":{"type":"object","properties":{"account_id":{"type":"integer"},"amount":{"type":"string"},"source_label":{"type":"string"},"reason":{"type":"string"},"request_id":{"type":"string"},"confirmation":{"type":"string"}},"required":["account_id","amount","source_label","reason","request_id","confirmation"]}}
]
TOOL_MAP = {name: getattr(operations, name) for name in (
    "search_customers","get_customer_details","update_customer_profile",
    "update_customer_controls","credit_virtual_account"
)}


def _response(request_id, result=None, error=None, status=200):
    payload = {"jsonrpc":"2.0","id":request_id}
    if error is not None: payload["error"] = error
    else: payload["result"] = result
    response = JsonResponse(payload, status=status)
    response["MCP-Protocol-Version"] = "2025-03-26"
    response["Cache-Control"] = "no-store"
    return response


@csrf_exempt
def mcp_endpoint(request):
    if request.method != "POST":
        response = HttpResponse(status=405)
        response["Allow"] = "POST"
        return response
    expected = os.environ.get("ADMIN_MCP_API_KEY", "")
    auth = request.headers.get("Authorization", "")
    supplied = auth[7:] if auth.lower().startswith("bearer ") else ""
    if not expected or not supplied or not hmac.compare_digest(supplied, expected):
        return JsonResponse({"error":"Unauthorized"}, status=401)
    if len(request.body) > 65536:
        return JsonResponse({"error":"Request too large"}, status=413)
    try:
        payload = json.loads(request.body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return _response(None, error={"code":-32700,"message":"Parse error"}, status=400)
    if not isinstance(payload, dict) or payload.get("jsonrpc") != "2.0":
        return _response(payload.get("id") if isinstance(payload,dict) else None,
                         error={"code":-32600,"message":"Invalid Request"}, status=400)
    method = payload.get("method")
    request_id = payload.get("id")
    params = payload.get("params") or {}
    if method == "notifications/initialized":
        return HttpResponse(status=202)
    if method == "initialize":
        return _response(request_id, {
            "protocolVersion":"2025-03-26",
            "capabilities":{"tools":{"listChanged":False}},
            "serverInfo":{"name":"Offshore Bank Admin","version":"1.0.0"},
            "instructions":"Use customer lookup tools to identify the exact customer. Never expose credentials or full card data. Obtain explicit user confirmation before every mutation. Credits are virtual USD ledger entries only."
        })
    if method == "ping":
        return _response(request_id, {})
    if method == "tools/list":
        return _response(request_id, {"tools":TOOLS})
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if name not in TOOL_MAP or not isinstance(arguments, dict):
            return _response(request_id, error={"code":-32602,"message":"Unknown tool or invalid arguments"})
        try:
            result = TOOL_MAP[name](**arguments)
            is_error = isinstance(result, dict) and "error" in result
            return _response(request_id, {"content":[{"type":"text","text":json.dumps(result, default=str)}],
                                          "isError":is_error})
        except Exception:
            logger.exception("MCP tool failed: %s", name)
            return _response(request_id, {"content":[{"type":"text","text":"The operation failed. No success should be assumed."}],
                                          "isError":True})
    if method and method.startswith("notifications/"):
        return HttpResponse(status=202)
    return _response(request_id, error={"code":-32601,"message":"Method not found"}, status=404)
