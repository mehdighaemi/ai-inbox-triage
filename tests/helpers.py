import json, re, urllib.parse, urllib.request, urllib.error

from app.clients import HttpClients
from app.core import TriageService
from app.mocks import MockServer
from app.server import TriageServer

SECRET = "test-webhook-secret"
APPROVAL_SECRET = "test-approval-secret-0123456789"


class Env:
    def __init__(self, model="mock-claude-fixture", approval_secret=APPROVAL_SECRET):
        self.mock = MockServer().start()
        self.clients = HttpClients(
            claude_base=self.mock.base_url, telegram_base=self.mock.base_url,
            send_base=self.mock.base_url, sleep=lambda s: None,
            rand=lambda: 0.5)
        self.service = TriageService(self.clients, approval_secret=approval_secret,
                                     model=model)
        self.server = TriageServer(self.service, SECRET).start()
        self.service.approval_base_url = self.server.base_url

    def stop(self):
        self.server.stop(); self.mock.stop()

    def post_inbox(self, payload, secret=SECRET, headers=None):
        h = {"X-Webhook-Secret": secret, **(headers or {})}
        return self.post("/webhook/inbox", payload, h)

    def post(self, path, payload, headers=None):
        req = urllib.request.Request(
            self.server.base_url + path, data=json.dumps(payload).encode(),
            headers={"Content-Type": "application/json", **(headers or {})},
            method="POST")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def get_url(self, url):
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def get_raw(self, url):
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                return r.status, r.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            return e.code, e.read().decode("utf-8", "replace")

    def click_url(self, url):
        """Simulate the human: open the button link (GET confirmation
        page, no state change), then submit its POST form."""
        status, page = self.get_raw(url)
        assert status == 200 and 'method="post"' in page, page[:200]
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(url).query))
        return self.post("/approval/decide",
                         {"ref": q.get("ref", ""), "decision": q.get("decision", ""),
                          "token": q.get("token", "")})

    def get(self, path, headers=None):
        req = urllib.request.Request(self.server.base_url + path,
                                     headers=headers or {})
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read() or b"{}")

    def buttons(self, index=-1):
        msg = self.mock.state.telegram_messages[index]
        kb = msg.get("reply_markup", {}).get("inline_keyboard", [[]])[0]
        return {b["text"].lower(): b["url"] for b in kb}

    def state(self, ref):
        return self.service.by_ref[ref]


def sales_payload(mid="m-1", **kw):
    p = {"message": "Hi, could you send pricing for a small team and book a demo?",
         "sender": "alice@example.com", "channel": "email", "message_id": mid}
    p.update(kw)
    return p


def token_ref(url):
    return (re.search(r"token=([0-9a-f]+)", url).group(1),
            re.search(r"ref=(msg_[0-9a-f]+)", url).group(1))
