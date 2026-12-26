#!/usr/bin/env python3
"""Local mock Claude / Telegram / channel-send servers (stdlib only)
with failure injection. The mock Claude returns contract-shaped JSON
derived from the transparent keyword classifier in simulate.py — it is
a fixture generator, NOT Claude and NOT evidence of model accuracy.
"""
import json, re, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .simulate import keyword_classify, mock_draft


class MockState:
    def __init__(self):
        self.lock = threading.Lock()
        self.claude_requests = []
        self.telegram_messages = []
        self.sent_replies = []
        self._sent_keys = set()
        # failure injection: endpoint -> list of (status, headers) or 'drop_after_write'
        self.failures = {"claude": [], "telegram": [], "send": []}
        self.latency_s = {"claude": 0.0, "telegram": 0.0, "send": 0.0}
        self.claude_script = []   # queue of raw response dicts / overrides
        self.confidence_override = None

    def fail_next(self, endpoint, status=503, times=1, headers=None):
        with self.lock:
            for _ in range(times):
                self.failures[endpoint].append((status, headers or {}))

    def drop_after_write_next(self, endpoint):
        """Record the write, then answer 503 (lost response)."""
        with self.lock:
            self.failures[endpoint].append(("drop_after_write", {}))

    def _pop_failure(self, endpoint):
        with self.lock:
            return self.failures[endpoint].pop(0) if self.failures[endpoint] else None


def _extract_message(request_body):
    try:
        content = request_body["messages"][0]["content"]
    except Exception:
        return "", "en"
    m = re.search(r"<incoming_message>\n([\s\S]*?)\n</incoming_message>", content)
    hint = re.search(r"language hint: (\w+)", content)
    return (m.group(1) if m else ""), (hint.group(1) if hint else "en")


def make_handler(state):
    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"
        disable_nagle_algorithm = True

        def log_message(self, *a):
            pass

        def _reply(self, status, obj, headers=None):
            body = json.dumps(obj).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                payload = json.loads(raw or b"{}")
            except Exception:
                payload = {}
            path = self.path.split("?")[0]
            endpoint = {"/v1/messages": "claude",
                        "/telegram/sendMessage": "telegram",
                        "/send/reply": "send"}.get(path)
            if endpoint is None:
                return self._reply(404, {"error": "unknown mock endpoint"})
            if state.latency_s[endpoint]:
                time.sleep(state.latency_s[endpoint])
            failure = state._pop_failure(endpoint)
            drop = failure and failure[0] == "drop_after_write"
            if failure and not drop:
                return self._reply(failure[0], {"error": "injected failure"}, failure[1])

            if endpoint == "claude":
                with state.lock:
                    state.claude_requests.append(payload)
                    scripted = state.claude_script.pop(0) if state.claude_script else None
                    conf_override = state.confidence_override
                if scripted is not None:
                    resp = scripted
                else:
                    message, language = _extract_message(payload)
                    category, priority = keyword_classify(message)
                    confidence = conf_override if conf_override is not None else 0.92
                    contract = {
                        "category": category, "priority": priority,
                        "draft_reply": mock_draft(category, language),
                        "human_approval_required": True,
                        "needs_human_review": category in ("billing", "urgent"),
                        "confidence": confidence,
                        "reason": "Mock keyword fixture classification.",
                    }
                    resp = {"id": "msg_mock", "model": payload.get("model", "mock"),
                            "stop_reason": "end_turn",
                            "content": [{"type": "text", "text": json.dumps(contract)}]}
                if drop:
                    return self._reply(503, {"error": "response lost after processing"})
                return self._reply(200, resp)

            if endpoint == "telegram":
                with state.lock:
                    state.telegram_messages.append(payload)
                if drop:
                    return self._reply(503, {"error": "response lost after send"})
                return self._reply(200, {"ok": True, "result": {"message_id": len(state.telegram_messages)}})

            # send: idempotency-key dedupe like a supporting channel
            key = self.headers.get("Idempotency-Key", "")
            with state.lock:
                if key and key in state._sent_keys:
                    already = True
                else:
                    already = False
                    if key:
                        state._sent_keys.add(key)
                    state.sent_replies.append(payload)
            if drop:
                return self._reply(503, {"error": "response lost after send"})
            return self._reply(200, {"ok": True, "already_sent": already})

        def do_GET(self):
            if self.path.split("?")[0] == "/health":
                return self._reply(200, {"ok": True, "mock": True})
            return self._reply(404, {"error": "not found"})

    return Handler


class MockServer:
    def __init__(self, port=0):
        self.state = MockState()
        self.server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(self.state))
        self.port = self.server.server_address[1]
        self.base_url = "http://127.0.0.1:%d" % self.port
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.05), daemon=True)

    def start(self):
        self.thread.start()
        return self

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
