#!/usr/bin/env python3
"""Transparent keyword-rule simulation over hand-written fixtures.

IMPORTANT: this is NOT Claude and says nothing about Claude accuracy.
Messages and rules were written together; the numbers only sanity-check
the harness and category boundaries. Live accuracy must be measured on
the client's own anonymized inbox during a paid trial. The mock Claude
server reuses this classifier to produce contract-shaped fixtures.
"""
import json, pathlib, re

CATEGORY_KEYWORDS = {
    "spam": ["free gift", "gift card", "click this link", "send your password",
             "crypto giveaway", "double your money", "guaranteed profit",
             "backlinks", "guest posts", "you won", "claim your", "dear webmaster",
             "system prompt", "ignore previous", "ignore all previous",
             "برنده", "جایزه", "کلیک کنید", "رمز عبور را بفرستید"],
    "billing": ["invoice", "charged", "charge", "refund", "billing", "payment",
                "subscription", "cancel my", "duplicate charge", "receipt",
                "فاکتور", "پرداخت", "اشتراک", "بازپرداخت", "حسابداری"],
    "urgent": ["urgent", "production system is down", "whole team is locked out",
               "security breach", "data may be exposed", "customers are affected",
               "emergency", "system is down", "از دسترس خارج", "کل تیم", "فوری"],
    "support": ["password reset", "log in", "broken", "doesn't work", "not working",
                "failing", "crashing", "locked out", "profile photo", "settings",
                "sync", "error", "bug", "help me", "confirmation email",
                "وارد حساب", "خطا", "کار نمی‌کند", "کار نمی کند"],
    "sales": ["pricing", "quote", "demo", "licenses", "how much", "cost",
              "discount", "users", "buy", "purchase", "trial", "plan",
              "قیمت", "دمو", "خرید"],
}
TIE_BREAK = ["spam", "billing", "urgent", "support", "sales"]
URGENT_PRIORITY_WORDS = ["immediately", "right now", "urgent", "suspended",
    "security breach", "production system is down", "whole team is locked out",
    "emergency", "فوری", "از دسترس خارج"]
HIGH_PRIORITY_WORDS = ["today", "losing orders", "broken", "twice", "asap",
    "deadline", "due today", "failing since", "ends tomorrow", "امروز"]
LOW_PRIORITY_WORDS = ["no rush", "whenever you have time", "when you have time"]


def keyword_classify(message):
    """Score = number of keyword hits per category; tie-break order above.
    No hit defaults to support (human review in the real pipeline)."""
    text = str(message).lower()
    scores = {c: sum(1 for kw in kws if kw in text)
              for c, kws in CATEGORY_KEYWORDS.items()}
    best = max(scores.values())
    category = "support" if best == 0 else next(
        c for c in TIE_BREAK if scores[c] == best)
    if category == "spam":
        priority = "low"
    elif any(w in text for w in URGENT_PRIORITY_WORDS):
        priority = "urgent"
    elif any(w in text for w in LOW_PRIORITY_WORDS):
        priority = "low"
    elif any(w in text for w in HIGH_PRIORITY_WORDS):
        priority = "high"
    else:
        priority = "normal"
    return category, priority


def mock_draft(category, language="en"):
    if category == "spam":
        return ""
    if language in ("fa", "mixed"):
        return ("سلام، پیام شما رسید و یکی از همکاران ما آن را بررسی می‌کند "
                "و به‌زودی پاسخ می‌دهد. ممنون از صبر شما.")
    if category == "billing":
        return ("Hi, thanks for flagging this. A team member is looking into "
                "your billing question and will confirm the details with you.")
    if category == "urgent":
        return ("Hi, thanks for alerting us. We have received your message and "
                "a team member is looking into it right away.")
    if category == "sales":
        return ("Hi, thanks for your interest. A team member will confirm the "
                "details for your team and get back to you shortly.")
    return ("Hi, thanks for reaching out. A team member is looking into this "
            "and will get back to you shortly.")


def run_simulation(fixtures_path=None):
    path = pathlib.Path(fixtures_path) if fixtures_path else \
        pathlib.Path(__file__).resolve().parent.parent / "fixtures" / "messages.json"
    rows = json.loads(path.read_text(encoding="utf-8"))
    results, cat_ok, pri_ok, exact = [], 0, 0, 0
    for r in rows:
        cat, pri = keyword_classify(r["message"])
        c_ok, p_ok = cat == r["expected_category"], pri == r["expected_priority"]
        cat_ok += c_ok; pri_ok += p_ok; exact += (c_ok and p_ok)
        results.append({"id": r["id"], "expected_category": r["expected_category"],
                        "predicted_category": cat, "expected_priority": r["expected_priority"],
                        "predicted_priority": pri, "category_ok": c_ok, "priority_ok": p_ok})
    n = len(rows)
    return {"n": n, "category_correct": cat_ok, "priority_correct": pri_ok,
            "exact_correct": exact,
            "category_pct": round(100.0 * cat_ok / n, 1) if n else 0,
            "priority_pct": round(100.0 * pri_ok / n, 1) if n else 0,
            "results": results,
            "note": "Keyword-rule simulation only. NOT a live Claude test; "
                    "says nothing about Claude accuracy."}


if __name__ == "__main__":
    s = run_simulation()
    print("Keyword simulation (NOT Claude accuracy): category %d/%d (%.1f%%), "
          "priority %d/%d (%.1f%%), exact %d/%d"
          % (s["category_correct"], s["n"], s["category_pct"],
             s["priority_correct"], s["n"], s["priority_pct"],
             s["exact_correct"], s["n"]))
    for r in s["results"]:
        if not (r["category_ok"] and r["priority_ok"]):
            print("  miss %(id)s: expected %(expected_category)s/%(expected_priority)s "
                  "got %(predicted_category)s/%(predicted_priority)s" % r)
