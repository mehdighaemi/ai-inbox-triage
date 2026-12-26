# SOP — AI Inbox Triage (one page)

**Purpose:** each inbox message is validated, deduplicated, PII-
redacted and injection-screened; Claude classifies and drafts under a
strict JSON contract; a human approves/edits/rejects every send;
anything doubtful goes to human review + DLQ. Reference implementation; contract-
tested locally, not live-tested. Full detail: `docs/ops-runbook.md`,
`docs/prompts.md`.

## Daily (5–10 min)
1. Clear `awaiting_approval` (oldest first; approval links expire 72h).
2. Clear the human-review queue (`needs_human_review_*`): reply
   manually from the original inbox, update the `Messages` row.
3. Check DLQ: queued >1h or `dead` rows need a decision (see below).
4. Read the daily report: volume by category, queue growth, errors.

## When something breaks
| Symptom | Likely cause | Action |
|---|---|---|
| Everything queues for review | Claude API down / invalid output / unconfigured secret | Check credential + model; humans reply manually meanwhile — nothing was auto-sent |
| Approval buttons missing | Telegram ops chat unreachable | Handle from the sheet; check bot/chat ID |
| Send failed / unconfirmed | Channel error after approve | **Check the channel first**; resend manually only if it truly did not arrive; never approve again |
| DLQ `dead` rows | Attempt cap / non-replayable stage | Human decision per row; purge payload after handling |
| ≥5 errors/hour | Credential/quota systemic issue | Check Claude/Telegram/Sheets credentials and quotas |

## Rules that must not be "simplified" away
- Nothing auto-sends; a send is never auto-retried.
- Model output always passes the JSON-contract validator in code.
- Doubtful spam is queued, never auto-deleted.
- Secrets only in n8n credentials; alerts carry redacted excerpts only.
- Threshold/prompt changes ship with a test run attached
  (`python3 -m tests.run_all`, `node tests/run_code_nodes.js`,
  `python3 verify_workflow.py`) and a note in `docs/prompts.md`.

## Escalation
Pipeline owner → `Errors`/`DLQ` tabs + correlation ID before touching
nodes. Retention: drafts and DLQ payloads are inbox data — protect the
sheet, purge DLQ rows after handling.
