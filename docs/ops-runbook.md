# Ops runbook — AI Inbox Triage

What to do when an alert fires. Golden rule: **nothing auto-sends, and a
send is never auto-retried** — check the log row / channel before any
manual resend.

| Alert / status | Meaning | Action |
|---|---|---|
| Human review needed (`needs_human_review_*`) | Low confidence, injection suspected, unsafe draft, invalid model output, API failure, or unconfigured model/secret | Open the original inbox, reply manually, update the `Messages` row. The alert shows a redacted excerpt only. |
| `needs_human_review_api_error` + DLQ `model_api` | Claude API failed after retries (kind in alert: 429 / 5xx / auth / bad request) | Auth/bad-request: fix credential/model. 429/5xx: wait; DLQ replay resolves the row, human queue entry remains the action item. |
| Approval request failed + DLQ `telegram_approval` | Ops chat unreachable after retries | Check bot/chat ID; handle the message manually from the sheet. Do not expect buttons. |
| Send failed (`send_failed_needs_human`, DLQ `send_reply_human_check`) | Send unconfirmed; may have delivered | **Check the channel first.** Only resend manually if it truly did not arrive. Never approve again. |
| DLQ queued > 1h (health alert) | Replay disabled or backoff/failures accumulating | Check DLQ tab stages; enable replay per README only after the mark-done verification. |
| DLQ dead (24h) | Attempt cap, non-replayable stage, or 4xx replay | Human decision per row; purge payload after handling. |
| ≥5 errors/hour | Workflow errors bursting | Open the `Errors` tab (execution data saving is off by design, so there is no retained node state to inspect); check Sheets/Telegram/Claude credentials and quotas. |
| Daily report: awaiting_approval growing | Humans not deciding; links expire at 72h | Nudge approvers; expired rows need manual handling. |
| Duplicate deliveries spike | Channel adapter retrying | Check adapter; dedupe already prevents second approvals/sends. |

Retention: `Messages.draft_reply` stores the complete approved/held draft
and DLQ `payload_json` stores the intake payload for replay. Protect the
spreadsheet like inbox data, purge DLQ rows after replay/handling, and
set retention for `Rejected`/`Duplicates`. A wrong-token approval click re-shows fresh buttons (max 3 attempts, then `invalid_approval_token_not_sent` — handle manually); it never sends and never kills a legitimate approval on the first bad click.
