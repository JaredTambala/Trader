"""ASGI request observations without request bodies, URLs, headers or exception prose."""
import asyncio
from time import monotonic
from uuid import uuid4

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from trader_logging import RuntimeLogger, bind_context
from .diagnostics import console_logging, emit


class RequestDiagnostics:
    """Emit one terminal request event and return a server-generated request identifier."""

    def __init__(self, app: ASGIApp, *, logger: RuntimeLogger) -> None:
        """Bind the composed application and its sink without installing global handlers."""
        self.app, self.logger = app, logger

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Keep concurrent requests isolated and project only known route templates."""
        if scope['type'] != 'http':
            await self.app(scope, receive, send)
            return
        request_id = uuid4().hex
        started = monotonic()
        status = 500
        response_started = False
        failed = False
        cancelled = False
        async def observed_send(message: Message) -> None:
            nonlocal status, response_started
            if message['type'] == 'http.response.start':
                status = message['status']
                response_started = True
                message = {**message, 'headers': [*message.get('headers', []), (b'x-request-id', request_id.encode())]}
            await send(message)
        with console_logging(self.logger), bind_context(operation_id=request_id, request_id=request_id):
            try:
                await self.app(scope, receive, observed_send)
            except asyncio.CancelledError:
                cancelled = True
                raise
            except Exception:
                failed = True
                if response_started:
                    raise RuntimeError('Console response failed after headers were sent') from None
                await JSONResponse({'code': 'internal_error', 'message': 'Console request failed'}, status_code=500)(scope, receive, observed_send)
            finally:
                route = getattr(scope.get('route'), 'path', '<unmatched>')
                method = scope.get('method')
                emit('console.request.cancelled' if cancelled else ('console.request.failed' if failed or status >= 500 else 'console.request.completed'),
                     'HTTP request outcome', level='WARNING' if cancelled else ('ERROR' if failed or status >= 500 else 'INFO'),
                     method=method if method in {'GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'} else 'OTHER',
                     route=route, status_code=status if response_started else None, elapsed_seconds=monotonic()-started)
