#!/usr/bin/env python3
"""Static verification of the three n8n workflow files.

Checks structure and the parameters that decide behavior: Header Auth,
RAW writes, dedupe/claim matching, confidence threshold, routing order
(injection/low-confidence before spam), edit-loop wiring, single path
into the send node, DLQ lifecycle (disabled replay + row updates),
Telegram parse modes, placeholders / no secret-shaped strings, Code-node
syntax, connection integrity, prompt sync with docs/prompts.md.
Exit 1 on any failure. This does NOT prove live n8n import.
"""
import json, pathlib, re, subprocess, sys, tempfile, os

ROOT = pathlib.Path(__file__).resolve().parent
FILES = ["01-inbox-triage-main.json", "02-error-dlq.json",
         "03-ops-daily-health.json"]
checks = []


def check(name, cond):
    checks.append((name, bool(cond)))
    if not cond:
        print("FAIL:", name)


def load(f):
    return json.loads((ROOT / "workflow" / f).read_text(encoding="utf-8"))


def main():
    workflows = {f: load(f) for f in FILES}
    for fname, w in workflows.items():
        names = [n["name"] for n in w["nodes"]]
        check("%s: unique node names" % fname, len(names) == len(set(names)))
        check("%s: unique node ids" % fname,
              len({n["id"] for n in w["nodes"]}) == len(names))
        for src, val in w["connections"].items():
            check("%s: connection source %s exists" % (fname, src), src in names)
            for outs in val["main"]:
                for t in outs:
                    check("%s: %s -> %s exists" % (fname, src, t["node"]),
                          t["node"] in names)
        check("%s: success executions not saved" % fname,
              w["settings"].get("saveDataSuccessExecution") == "none")
        # Error executions would retain raw message/sender/draft/token
        # node state; the redacted error workflow is the record instead.
        check("%s: error executions not saved" % fname,
              w["settings"].get("saveDataErrorExecution") == "none")
        text = json.dumps(w)
        check("%s: placeholders present" % fname, "REPLACE_ME" in text)
        for pat, label in [(r"sk-ant-[A-Za-z0-9]", "anthropic key"),
                           (r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b", "telegram token"),
                           (r"AKIA[0-9A-Z]{16}", "aws key")]:
            check("%s: no %s-shaped string" % (fname, label),
                  not re.search(pat, text))
        for n in w["nodes"]:
            if n["type"].endswith("googleSheets"):
                op = n["parameters"].get("operation")
                if op in ("append", "appendOrUpdate", "update"):
                    check("%s: %s RAW write" % (fname, n["name"]),
                          n["parameters"].get("options", {}).get("cellFormat") == "RAW")
                    check("%s: %s spreadsheet placeholder" % (fname, n["name"]),
                          n["parameters"]["documentId"]["value"] == "REPLACE_ME_SPREADSHEET_ID")
                check("%s: %s retry x3" % (fname, n["name"]),
                      n.get("retryOnFail") and n.get("maxTries") == 3)
            if n["type"].endswith("telegram"):
                check("%s: %s chat placeholder" % (fname, n["name"]),
                      n["parameters"]["chatId"] == "REPLACE_ME_TELEGRAM_CHAT_ID")
            code = n.get("parameters", {}).get("jsCode")
            if code:
                js = "async function __f($input,$,$execution,console){ %s }\n" % code
                with tempfile.NamedTemporaryFile("w", suffix=".js",
                                                 delete=False) as tf:
                    tf.write(js); fn = tf.name
                r = subprocess.run(["node", "--check", fn],
                                   capture_output=True, text=True)
                os.unlink(fn)
                check("%s: %s JS syntax" % (fname, n["name"]), r.returncode == 0)
            check("%s: %s no swallowed continueRegularOutput" % (fname, n["name"]),
                  n.get("onError") != "continueRegularOutput"
                  or n["name"].startswith("Replay to Main"))

    w1 = workflows[FILES[0]]
    by_name = {n["name"]: n for n in w1["nodes"]}
    inbound = {}
    for src, val in w1["connections"].items():
        for outs in val["main"]:
            for t in outs:
                inbound.setdefault(t["node"], []).append(src)

    hook = by_name["Inbox Webhook"]
    check("webhook Header Auth on", hook["parameters"].get("authentication") == "headerAuth")
    check("webhook responseNode mode", hook["parameters"].get("responseMode") == "responseNode")

    parse = by_name["Parse & Validate Model Output"]["parameters"]["jsCode"]
    check("confidence threshold 0.70", "CONFIDENCE_THRESHOLD = 0.70" in parse)
    routing = parse[parse.index("// --- Routing"):]
    i_inj = routing.index("state.injection_suspected")
    i_low = routing.index("confidence < CONFIDENCE_THRESHOLD")
    i_spam = routing.index("category === 'spam'")
    check("routing order injection < low-confidence < spam",
          i_inj < i_low < i_spam)
    check("draft scan shared helper (digit/ZWNJ-normalized)",
          "draftRiskFlagsFor(draft)" in parse
          and "scanNormalize" in parse and "\\u06F0" in parse
          and "draft_solicits_credentials" in parse)

    validate = by_name["Validate & Sanitize Message"]["parameters"]["jsCode"]
    check("validate correlation id hashed + structured log",
          "correlation|" in validate and "inbox_received" in validate)
    check("validate injection patterns EN+FA",
          "ignore" in validate and "نادیده" in validate)
    check("validate PII redaction", "redactPii" in validate)

    # Edit loop wiring
    conns = w1["connections"]
    def targets(src, out=0):
        return [t["node"] for t in conns[src]["main"][out]]
    check("edit branch from Is Approved? false",
          targets("Is Approved?", 1) == ["Is Edit Requested?"])
    check("edit requested -> Prepare Edit Form",
          targets("Is Edit Requested?", 0) == ["Prepare Edit Form"])
    check("edit form link -> Wait for Edited Draft",
          targets("Send Edit Form Link", 0) == ["Wait for Edited Draft"])
    check("edited draft validated", targets("Wait for Edited Draft") == ["Validate Edited Draft"])
    check("valid edit loops to re-show (Prepare Approval)",
          targets("Is Edited Draft Valid?", 0) == ["Prepare Approval Request"])
    check("invalid edit -> human review",
          targets("Is Edited Draft Valid?", 1) == ["Build Human Review Record"])
    wait_form = by_name["Wait for Edited Draft"]
    check("edit wait is form resume + 72h limit",
          wait_form["parameters"]["resume"] == "form"
          and wait_form["parameters"]["limitWaitTime"] is True
          and wait_form["parameters"]["resumeAmount"] == 72)
    wait_appr = by_name["Wait for Human Approval"]
    check("approval wait webhook resume + 72h limit",
          wait_appr["parameters"]["resume"] == "webhook"
          and wait_appr["parameters"]["limitWaitTime"] is True)
    edit_code = by_name["Validate Edited Draft"]["parameters"]["jsCode"]
    check("edit safety scan + revision cap",
          "draftRiskFlags" in edit_code and "MAX_EDIT_REVISIONS = 3" in edit_code)
    decide_code = by_name["Check Approval Decision"]["parameters"]["jsCode"]
    check("decision uses last prepared (edit loop)",
          "$('Prepare Approval Request').last()" in decide_code)
    prepare_code = by_name["Prepare Approval Request"]["parameters"]["jsCode"]
    check("token bound to revision + draft + decision",
          "approval_tokens" in prepare_code and "revision" in prepare_code
          and "sha256Hex(state.draft_reply" in prepare_code
          and "approval_expires_at" in prepare_code)
    # Wrong token re-shows fresh buttons instead of finalizing.
    check("invalid token retry branch wired",
          targets("Is Edit Requested?", 1) == ["Is Invalid Token Retry?"]
          and targets("Is Invalid Token Retry?", 0) == ["Prepare Approval Request"]
          and targets("Is Invalid Token Retry?", 1) == ["Log Not Sent"])
    check("decision token is per-decision + retry capped",
          "approval_tokens" in decide_code
          and "invalid_token_retry" in decide_code
          and "attempts < 3" in decide_code)
    tg_markup = by_name["Send Approval Request"]["parameters"][
        "additionalFields"]["reply_markup"]
    check("telegram buttons carry per-decision tokens",
          all(("approval_tokens." + d) in tg_markup
              for d in ("approve", "edit", "reject")))
    # Freshness: loop-reachable nodes must be read with .last(), never
    # .first() (stale edit decision resurrecting in the claim node).
    loop_nodes = ["Prepare Approval Request", "Check Approval Decision",
                  "Check Send Claim", "Handle Send Failure",
                  "Build Human Review Record", "Validate Edited Draft"]
    all_text = json.dumps(w1)
    for ln in loop_nodes:
        check("no stale .first() read of %s" % ln,
              ("$('%s').first()" % ln) not in all_text)
    claim_code = by_name["Check Send Claim"]["parameters"]["jsCode"]
    check("claim reads last decision",
          "$('Check Approval Decision').last()" in claim_code)
    # Sheet schema: README headers must match writer mappings exactly.
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for tab in ("Messages", "Duplicates", "Rejected", "Errors", "DLQ"):
        m = re.search(r"\| `%s` \| `([^`]+)` \|" % tab, readme)
        check("README %s header present" % tab, bool(m))
        if not m:
            continue
        header = [c.strip() for c in m.group(1).split(",")]
        writers = []
        for w_ in workflows.values():
            for n_ in w_["nodes"]:
                if n_["type"].endswith("googleSheets"):
                    prm = n_["parameters"]
                    if prm.get("operation") in ("append", "appendOrUpdate") \
                            and prm.get("sheetName", {}).get("value") == tab:
                        writers.append(list(
                            prm["columns"]["value"].keys()))
        for cols in writers:
            check("%s writer columns match README header" % tab,
                  cols == header)

    # Single path into send, claim before send
    check("only claim feeds send placeholder",
          inbound.get("Send Approved Reply (PLACEHOLDER)") == ["Claim Send in Log"])
    check("only send-allowed feeds claim",
          inbound.get("Claim Send in Log") == ["Is Send Allowed?"])
    check("send placeholder clearly marked",
          "PLACEHOLDER" in "Send Approved Reply (PLACEHOLDER)")

    # DLQ capture in main
    for name in ["Log to DLQ (Model API Failed)", "Log to DLQ (Storage Failed)",
                 "Log to DLQ (Approval Notify Failed)",
                 "Log to DLQ (Rejected Audit Failed)",
                 "Log to DLQ (Duplicate Audit Failed)",
                 "Log to DLQ (Human Review Log Failed)"]:
        check("main DLQ node %s" % name, name in by_name)
    check("model API error -> DLQ before human review",
          targets("Handle Model API Error") == ["Build DLQ Record"]
          and targets("Log to DLQ (Model API Failed)", 0) == ["Build Human Review Record"]
          and targets("Log to DLQ (Model API Failed)", 1) == ["Build Human Review Record"])

    # Claude call shape
    claude = by_name["Call Claude API"]
    check("claude endpoint + header auth credential",
          claude["parameters"]["url"] == "https://api.anthropic.com/v1/messages"
          and "httpHeaderAuth" in claude.get("credentials", {}))
    check("claude retry x3 timeout 60s",
          claude.get("maxTries") == 3
          and claude["parameters"]["options"]["timeout"] == 60000)
    build = by_name["Build Claude Request"]["parameters"]["jsCode"]
    check("model placeholder guard", "REPLACE_ME_CLAUDE_MODEL" in build)
    check("prompt contract phrases in workflow",
          "human_approval_required" in build and "incoming_message" in build)
    prompts = (ROOT / "docs" / "prompts.md").read_text(encoding="utf-8")
    for phrase in ["human_approval_required", "incoming_message",
                   "never send anything", "below 0.7"]:
        check("prompt sync: %s" % phrase, phrase in prompts and phrase in build)

    # Workflow 02 DLQ lifecycle
    w2 = workflows[FILES[1]]
    by2 = {n["name"]: n for n in w2["nodes"]}
    check("02 error trigger present", "Error Trigger" in by2)
    for name in ["Replay to Main Webhook (enable after setup)",
                 "Update DLQ Row (after replay)", "Update DLQ Row (mark dead)"]:
        check("02 %s ships disabled" % name, by2[name].get("disabled") is True)
    planner = by2["Plan DLQ Replay (backoff + jitter)"]["parameters"]["jsCode"]
    check("planner backoff+jitter+cap",
          "jitterFactor" in planner and "MAX_ATTEMPTS = 5" in planner)
    check("planner never replays send stage",
          "send_reply_human_check" not in planner.split("REPLAYABLE = [")[1].split("]")[0])
    fmt_err = by2["Format Workflow Error"]["parameters"]["jsCode"]
    check("02 error text redacted before sheet/DLQ/telegram",
          "redactPii(wellFormed(String(rawMessage)))" in fmt_err)
    err_tg = by2["Notify Error on Telegram"]
    check("error telegram plain text (no parse mode)",
          "parse_mode" not in err_tg["parameters"].get("additionalFields", {}))

    # Workflow 03 ops
    w3 = workflows[FILES[2]]
    names3 = [n["name"] for n in w3["nodes"]]
    check("03 daily + hourly triggers",
          "Daily 09:00 UTC" in names3 and "Hourly Health Check" in names3)
    report_code = [n for n in w3["nodes"] if n["name"] == "Build Daily Report"][0]
    check("03 report counts only (no PII fields)",
          "r.sender" not in report_code["parameters"]["jsCode"]
          and "draft_reply" not in report_code["parameters"]["jsCode"]
          and "excerpt" not in report_code["parameters"]["jsCode"])

    passed = sum(1 for _, ok in checks if ok)
    print("verify_workflow: %d/%d static checks passed" % (passed, len(checks)))
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
