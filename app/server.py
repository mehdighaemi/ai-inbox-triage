#!/usr/bin/env python3
"""Reference webhook server (stdlib only).

POST /webhook/inbox     Header Auth (X-Webhook-Secret), JSON body
GET  /approval/decide   confirmation page ONLY (no state change, so a
                        link scanner/prefetcher decides nothing)
POST /approval/decide   {ref, token, decision} JSON or form; the only
                        state-changing decision path
POST /approval/edit     {ref, token, edited_draft}
GET  /health            liveness + DLQ depth (no PII)
GET  /internal/dlq      Header Auth; DLQ records (no PII by design)
GET  /internal/audit    Header Auth; audit trail (hashes only)
GET  /internal/report   Header Auth; daily-report counts
"""
import html, hmac, json, os, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, parse_qsl

from .clients import HttpClients
from .core import TriageService

MAX_BODY = 128 * 1024


def make_service(mock_base=None):
    base = mock_base or os.environ.get("MOCK_BASE_URL", "http://127.0.0.1:8792")
    clients = HttpClients(
        claude_base=os.environ.get("CLAUDE_BASE_URL", base),
        telegram_base=os.environ.get("TELEGRAM_BASE_URL", base),
        send_base=os.environ.get("SEND_BASE_URL", base),
        claude_api_key=os.environ.get("CLAUDE_API_KEY", "REPLACE_ME"),
        telegram_chat_id=os.environ.get("TELEGRAM_CHAT_ID", "REPLACE_ME"),
        timeout_s=float(os.environ.get("DOWNSTREAM_TIMEOUT_S", "10")),
        max_attempts=int(os.environ.get("MAX_ATTEMPTS", "3")))
    return TriageService(
        clients,
        approval_secret=os.environ.get("APPROVAL_SECRET", "REPLACE_ME_APPROVAL_SECRET"),
        model=os.environ.get("CLAUDE_MODEL", "REPLACE_ME_CLAUDE_MODEL"),
        approval_base_url=os.environ.get("APPROVAL_BASE_URL", "http://127.0.0.1:8788"))


def make_handler(service, webhook_secret):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *a):
            pass

        def _reply(self, status, obj):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _reply_html(self, status, text):
            body = text.encode()
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _authed(self):
            given = self.headers.get("X-Webhook-Secret", "")
            return bool(webhook_secret) and hmac.compare_digest(given, webhook_secret)

        def _body(self):
            raw_len = self.headers.get("Content-Length")
            try:
                length = int(raw_len) if raw_len is not None else 0
            except ValueError:
                return None, (400, {"status": "rejected", "errors": ["invalid_content_length"]})
            if length < 0:
                return None, (400, {"status": "rejected", "errors": ["invalid_content_length"]})
            if length > MAX_BODY:
                self.rfile.read(min(length, MAX_BODY + 1))
                return None, (413, {"status": "rejected", "errors": ["payload_too_large"]})
            raw = self.rfile.read(length) if length else b""
            try:
                return json.loads(raw or b"{}"), None
            except Exception:
                return None, (400, {"status": "rejected", "errors": ["invalid_json"]})

        def do_POST(self):
            path = urlparse(self.path).path
            if path == "/webhook/inbox":
                if not self._authed():
                    return self._reply(401, {"status": "unauthorized"})
                payload, err = self._body()
                if err:
                    return self._reply(err[0], err[1])
                status, body = service.process(
                    payload, self.headers.get("X-Correlation-Id"))
                return self._reply(status, body)
            if path == "/approval/decide":
                ctype = self.headers.get("Content-Type", "")
                if "application/x-www-form-urlencoded" in ctype:
                    raw_len = self.headers.get("Content-Length")
                    try:
                        length = int(raw_len) if raw_len is not None else 0
                    except ValueError:
                        length = -1
                    if length < 0 or length > MAX_BODY:
                        return self._reply(400, {"status": "rejected",
                                                 "errors": ["invalid_body"]})
                    raw = self.rfile.read(length) if length else b""
                    payload = dict(parse_qsl(raw.decode("utf-8", "replace")))
                else:
                    payload, err = self._body()
                    if err:
                        return self._reply(err[0], err[1])
                    if not isinstance(payload, dict):
                        return self._reply(400, {"status": "rejected",
                                                 "errors": ["invalid_payload"]})
                status, body = service.decide(
                    str(payload.get("ref", "")), str(payload.get("decision", "")),
                    str(payload.get("token", "")))
                return self._reply(status, body)
            if path == "/approval/edit":
                payload, err = self._body()
                if err:
                    return self._reply(err[0], err[1])
                if not isinstance(payload, dict):
                    return self._reply(400, {"status": "rejected", "errors": ["invalid_payload"]})
                status, body = service.submit_edit(
                    str(payload.get("ref", "")), str(payload.get("token", "")),
                    payload.get("edited_draft"))
                return self._reply(status, body)
            if path == "/internal/dlq/process":
                if not self._authed():
                    return self._reply(401, {"status": "unauthorized"})
                return self._reply(200, service.process_dlq())
            return self._reply(404, {"status": "not_found"})

        def do_GET(self):
            parsed = urlparse(self.path)
            path, query = parsed.path, parse_qs(parsed.query)
            if path == "/health":
                return self._reply(200, service.health())
            if path == "/approval/decide":
                # Confirmation page only: GET never changes state.
                ref = html.escape((query.get("ref") or [""])[0], quote=True)
                decision = html.escape((query.get("decision") or [""])[0],
                                       quote=True)
                token = html.escape((query.get("token") or [""])[0], quote=True)
                page = ("<!doctype html><title>Confirm decision</title>"
                        "<h1>Confirm: %s</h1><p>Nothing has happened yet. "
                        "Confirming sends this decision; closing this page "
                        "decides nothing.</p>"
                        '<form method="post" action="/approval/decide">'
                        '<input type="hidden" name="ref" value="%s">'
                        '<input type="hidden" name="decision" value="%s">'
                        '<input type="hidden" name="token" value="%s">'
                        '<button type="submit">Confirm %s</button></form>'
                        % (decision, ref, decision, token, decision))
                return self._reply_html(200, page)
            if path in ("/internal/dlq", "/internal/audit", "/internal/report"):
                if not self._authed():
                    return self._reply(401, {"status": "unauthorized"})
                if path == "/internal/dlq":
                    return self._reply(200, {"dlq": service.dlq.public(),
                                             "depth": service.dlq.depth()})
                if path == "/internal/audit":
                    return self._reply(200, {"audit": service.audit})
                return self._reply(200, service.daily_report())
            return self._reply(404, {"status": "not_found"})

    return Handler


class TriageServer:
    def __init__(self, service, webhook_secret, port=0):
        self.server = ThreadingHTTPServer(
            ("127.0.0.1", port), make_handler(service, webhook_secret))
        self.port = self.server.server_address[1]
        self.base_url = "http://127.0.0.1:%d" % self.port
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.05), daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "8788"))
    secret = os.environ.get("INBOX_WEBHOOK_SECRET", "")
    if not secret:
        raise SystemExit("Set INBOX_WEBHOOK_SECRET (no default secret).")
    svc = make_service()
    srv = TriageServer(svc, secret, port).start()
    print("Inbox triage reference on %s (mock downstreams unless env points elsewhere)"
          % srv.base_url)
    srv.thread.join()
