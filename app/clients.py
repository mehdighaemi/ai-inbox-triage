#!/usr/bin/env python3
"""HTTP clients for Claude / Telegram / channel send, with retry,
exponential backoff + full jitter, Retry-After handling, per-attempt
timeout. Standard library only.

Endpoint shapes are the documented Claude Messages API shape plus a
thin adapter shape for Telegram/send used by the local mocks
(POST {base}/telegram/sendMessage, POST {base}/send/reply). No adapter
to a real channel ships in this sample; wiring one is a trial step.
"""
import json, random, time, urllib.error, urllib.request

from .core import build_claude_request, backoff_delay


class DownstreamError(Exception):
    def __init__(self, kind, status=None):
        super().__init__(kind)
        self.kind = kind
        self.status = status


def _request(url, payload, headers, timeout_s):
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            body = resp.read().decode("utf-8", "replace")
            return resp.status, (json.loads(body) if body else {}), {}
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8", "replace") if e.fp else ""
        try:
            parsed = json.loads(body) if body else {}
        except Exception:
            parsed = {}
        return e.code, parsed, dict(e.headers or {})
    except Exception as e:  # timeout / connection / DNS
        raise DownstreamError("network_error:" + type(e).__name__)


def call_with_retry(fn, max_attempts=3, base_s=0.5, cap_s=30.0,
                    sleep=time.sleep, rand=random.random):
    """Retry 429/5xx/network with backoff+jitter; honour Retry-After.
    Other 4xx fail immediately (retrying a bad request/auth only burns
    quota — a deliberate improvement over n8n's fixed retry policy)."""
    last = None
    for attempt in range(max_attempts):
        try:
            status, body, headers = fn()
        except DownstreamError as e:
            last = e
            if attempt + 1 >= max_attempts:
                raise
            sleep(backoff_delay(attempt, base_s, cap_s, rand))
            continue
        if 200 <= status < 300:
            return body
        kind = ("rate_limited_429" if status == 429 else
                "auth_error_401_403" if status in (401, 403) else
                "bad_request_400" if status == 400 else
                "server_error_%d" % status if status >= 500 else
                "http_%d" % status)
        last = DownstreamError(kind, status)
        retryable = status == 429 or status >= 500
        if not retryable or attempt + 1 >= max_attempts:
            raise last
        retry_after = headers.get("Retry-After") or headers.get("retry-after")
        delay = backoff_delay(attempt, base_s, cap_s, rand)
        if retry_after:
            try:
                delay = max(delay, min(float(retry_after), cap_s))
            except ValueError:
                pass
        sleep(delay)
    raise last or DownstreamError("unknown_error")


class HttpClients:
    def __init__(self, claude_base="http://127.0.0.1:8792",
                 telegram_base="http://127.0.0.1:8792",
                 send_base="http://127.0.0.1:8792",
                 claude_api_key="REPLACE_ME", telegram_chat_id="REPLACE_ME",
                 timeout_s=10.0, max_attempts=3, sleep=time.sleep,
                 rand=random.random, redact_before_model=True):
        self.claude_base = claude_base.rstrip("/")
        self.telegram_base = telegram_base.rstrip("/")
        self.send_base = send_base.rstrip("/")
        self.claude_api_key = claude_api_key
        self.telegram_chat_id = telegram_chat_id
        self.timeout_s = timeout_s
        self.max_attempts = max_attempts
        self.sleep = sleep
        self.rand = rand
        self.redact_before_model = redact_before_model
        self.attempt_counts = {"claude": 0, "telegram": 0, "send": 0}

    def _call(self, counter, url, payload, headers=None):
        def fn():
            self.attempt_counts[counter] += 1
            return _request(url, payload, headers or {}, self.timeout_s)
        return call_with_retry(fn, self.max_attempts, sleep=self.sleep, rand=self.rand)

    def classify(self, state, model):
        body = build_claude_request(state, model, redact=self.redact_before_model)
        return self._call("claude", self.claude_base + "/v1/messages", body,
                          {"x-api-key": self.claude_api_key,
                           "anthropic-version": "2023-06-01"})

    def telegram(self, text, buttons):
        payload = {"chat_id": self.telegram_chat_id, "text": text,
                   "parse_mode": "HTML", "disable_web_page_preview": True}
        if buttons:
            payload["reply_markup"] = {"inline_keyboard": buttons}
        return self._call("telegram", self.telegram_base + "/telegram/sendMessage", payload)

    def send_reply(self, state):
        # Idempotency-Key binds the channel send to message+revision so a
        # supporting channel can dedupe a retry after a lost response.
        payload = {"message_ref": state["message_ref"], "channel": state["channel"],
                   "sender": state["sender"], "text": state.get("draft_reply", ""),
                   "revision": state.get("revision", 0)}
        return self._call("send", self.send_base + "/send/reply", payload,
                          {"Idempotency-Key": "%s:r%d" % (state["message_key"],
                                                          state.get("revision", 0))})
