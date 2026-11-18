"""ASGI entrypoint serving Django and the protected ChatGPT MCP endpoint."""
import hmac
import os
from contextlib import asynccontextmanager

from django.core.asgi import get_asgi_application
from starlette.applications import Starlette
from starlette.routing import Mount
from starlette.types import ASGIApp, Receive, Scope, Send

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "offshorebank.settings")
django_app = get_asgi_application()

from banking.admin_mcp import mcp  # noqa: E402

mcp_app = mcp.streamable_http_app(
    streamable_http_path="/",
    stateless_http=True,
    json_response=True,
)


@asynccontextmanager
async def lifespan(app):
    async with mcp.session_manager.run():
        yield


class MCPBearerAuth:
    """Raw ASGI middleware; avoids wrapping streaming responses in BaseHTTPMiddleware."""
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        path = scope.get("path", "")
        if path.startswith("/mcp"):
            expected = os.environ.get("ADMIN_MCP_API_KEY", "")
            headers = dict(scope.get("headers", []))
            supplied = headers.get(b"authorization", b"").decode("latin1")
            token = supplied[7:] if supplied.lower().startswith("bearer ") else ""
            if not expected or not token or not hmac.compare_digest(token, expected):
                body = b'{"error":"Unauthorized"}'
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"),
                                        (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


app = Starlette(
    routes=[Mount("/mcp", app=mcp_app), Mount("/", app=django_app)],
    lifespan=lifespan,
)
app = MCPBearerAuth(app)
