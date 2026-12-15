"""Single job: expose ReviewService over HTTP (stdlib only, like mock_stock_api.py).

RBAC here is a simple header check (X-User-Id), as the challenge allows
("a user ID in a request header" is explicitly called out as sufficient).
Production would replace this with real auth (see docs/decisions/03-review-approve.md).

Run: python -m app.api            (serves on http://localhost:8090)
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, HTTPServer

from app.clock import clock_from_settings
from app.config import Settings
from app.reporting_db import ReportingDB
from app.review_service import InvalidTransition, NotAuthorized, QuoteNotFound, ReviewService
from app.store import Store

_APPROVE_RE = re.compile(r"^/quotes/([^/]+)/approve$")
_REJECT_RE = re.compile(r"^/quotes/([^/]+)/reject$")
_QUOTE_RE = re.compile(r"^/quotes/([^/]+)$")


def make_handler(service: ReviewService):
    class Handler(BaseHTTPRequestHandler):
        def _json(self, code: int, body) -> None:
            data = json.dumps(body, default=str).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _user_id(self) -> str | None:
            return self.headers.get("X-User-Id")

        def do_GET(self):
            if self.path == "/quotes":
                user_id = self._user_id()
                if not user_id:
                    return self._json(401, {"error": "X-User-Id header required"})
                quotes = service.list_pending_for(user_id)
                return self._json(200, [asdict(q) for q in quotes])
            m = _QUOTE_RE.match(self.path)
            if m:
                quote = service._store.get_quote(m.group(1))
                if quote is None:
                    return self._json(404, {"error": "not_found"})
                return self._json(200, asdict(quote))
            self._json(404, {"error": "unknown_route"})

        def do_POST(self):
            user_id = self._user_id()
            if not user_id:
                return self._json(401, {"error": "X-User-Id header required"})
            for pattern, action in ((_APPROVE_RE, "approve"), (_REJECT_RE, "reject")):
                m = pattern.match(self.path)
                if m:
                    draft_id = m.group(1)
                    try:
                        fn = service.approve if action == "approve" else service.reject
                        quote = fn(draft_id, user_id)
                        return self._json(200, asdict(quote))
                    except QuoteNotFound:
                        return self._json(404, {"error": "not_found"})
                    except NotAuthorized as e:
                        return self._json(403, {"error": str(e)})
                    except InvalidTransition as e:
                        return self._json(409, {"error": str(e)})
            self._json(404, {"error": "unknown_route"})

        def log_message(self, *a):
            pass

    return Handler


if __name__ == "__main__":
    settings = Settings.load()
    db = ReportingDB.load(settings.reporting_db_dir)
    clock = clock_from_settings(settings.processing_time)
    store = Store(settings.app_db_path)
    service = ReviewService(store, db, clock)
    port = int(os.environ.get("API_PORT", "8090"))
    print(f"Review & Approve API on http://localhost:{port}")
    HTTPServer(("", port), make_handler(service)).serve_forever()
