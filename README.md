# AI Inbox Triage — Claude drafts, a human approves, nothing auto-sends

![Cover](docs/cover.png)

**▶ [Watch the narrated demo](docs/demo.mp4)** — animated explainer with synthetic English voice-over and burned captions (not a screen recording, not a client result).

**AI drafts, human sends.** An authenticated inbox webhook that validates
and deduplicates each message, redacts PII (best-effort) and screens for
prompt injection before Claude classifies it and drafts a reply, checks
the model's output against a strict JSON contract in code, and puts a
human in charge of sending: confident clean drafts get Telegram
**Approve / Edit / Reject** buttons, Edit loops through a safety scan and
re-show for a fresh decision, and low-confidence (including doubtful
spam), suspected injection, unsafe drafts, invalid model output, and
model/API failures go to a human review queue plus a dead-letter queue —
**nothing is sent to the customer on those paths, and doubtful spam is
never auto-deleted.**

![Architecture](docs/architecture.png)

| | |
|---|---|
| **What this is** | A production-style reference implementation: **3 n8n workflow JSON files (live import not yet tested)** (main triage + approval/edit loop 69 nodes, error+DLQ 16, ops 15), a **runnable local reference implementation** (Python standard library only) with Claude/Telegram/send contract doubles and failure injection, documented prompts, architecture diagram, cover, and a 72-second narrated animated demo (`docs/demo.mp4`, English synthetic voice-over, burned captions + `demo.srt`/`demo.vtt` (WebVTT), −14 LUFS). |
| **Evidence (executed)** | **82/82 local Python tests pass** — 43 unit, 20 integration, 18 failure-mode, 1 light-load (240 messages, 20 concurrent clients, 0 errors, all 240 awaiting approval; recorded run 88.9 req/s, p50 48.9 ms, p95 1101.7 ms in the local test environment on a shared-CPU build machine — `test-report.md` is regenerated on every run and is the source of truth; load numbers are machine-dependent and not a capacity claim). The n8n Code-node JavaScript from all three workflows is executed directly: **74/74 cases** (validate/parse/route incl. draft-safety/injection/redaction bypass regressions, per-decision tokens, wrong-token re-show, edit → re-show → approve → send-claim with multi-run node histories, DLQ planner/classifier, error-workflow redaction, ops report/health). `verify_workflow.py`: **513 static checks pass** (Header Auth, RAW writes, routing order, edit-loop + invalid-token-retry wiring, no stale `.first()` reads of loop-reachable nodes, single path into send, sheet-schema vs README headers, DLQ disabled-replay lifecycle, placeholders, no secret-shaped strings, Code-node syntax, prompt sync). Keyword simulation over 36 hand-written messages: category 33/36 (91.7%), priority 35/36 (97.2%) — **that simulation is not Claude and says nothing about Claude accuracy** (see Local tests). |
| **Verification status** | No client, no production traffic, no business results. **Not yet imported into a live n8n and not live-tested with real Claude / Telegram / Google Sheets** — neither n8n nor Docker was available on the build machine and no API key was used, so everything above is contract-tested logic; live import is step one of a paid trial. The send step is a clearly marked placeholder node. All credentials are `REPLACE_ME` placeholders; sample data is fictional. |
| **Paid trial** | I connect this to one of your inboxes (via a small channel adapter), your sheet, your Telegram ops chat, and your Claude key; confirm categories, threshold, and draft rules with you; wire your real send channel; and run live test messages (sales, billing, confident spam, doubtful spam, injection attempt, duplicate, edit loop, API failure) so you see the real approval and queue behavior before any ongoing commitment. |

## Architecture

```
Inbox ──► Adapter ──► Auth webhook ──► Validate ──► Dedupe ──► Claude ──► Contract+0.70+safety
          (secret      (Header Auth)    redact*     message_key  classify   gates in code
           header)                     injection?                            │
                                                                             ▼
Send ◄── Claim ◄── Approve ◄── Telegram buttons ◄── clean draft     doubtful/invalid/
(placeholder)  (anti-dup)  │        ▲    │                            unsafe/API-fail
                           Edit ──► form ──► safety scan ──► re-show ──┘   │
                                                                             ▼
Ops: retry backoff+jitter · DLQ + replay* · error workflow · daily report · hourly health
     *redaction best-effort; DLQ replay ships disabled (see Resilience)
```

| Workflow | File | Role |
|---|---|---|
| 01 Main | `workflow/01-inbox-triage-main.json` | Webhook → validate/redact/injection-screen → dedupe → store (`received`, RAW) → 202 → Claude → strict contract + threshold + draft scan → spam log-only / human queue / Telegram approval with **edit → form → safety scan → re-show → re-approve loop** (max 3 revisions) → send claim → send placeholder. DLQ rows on model/storage/approval/audit failures. |
| 02 Error + DLQ | `workflow/02-error-dlq.json` | Wired as the Error Workflow for 01/03: logs to `Errors` + `DLQ` (workflow-error rows written `dead`, never replayed), plain-text Telegram alert (no parse mode, error text cannot break formatting). DLQ replay branch (15-min schedule, backoff + deterministic-jitter planner, outcome classifier, post-replay row update matched on `dlq_id`) ships **disabled** — HTTP node + both update nodes — until the main webhook URL + header credential are configured and one replay is verified to mark its row `done` without a second approval/send. |
| 03 Ops | `workflow/03-ops-daily-health.json` | Daily 09:00 UTC report (counts by status/category, human-queue size, awaiting approval, duplicates/rejected/errors, DLQ depth — counts only, no PII) and hourly health check alerting only on DLQ queued >1h, DLQ dead in 24h, or ≥5 errors/hour — silence means healthy. |

The reference implementation in `app/` mirrors the same contract
(outcomes, statuses, dedupe key, threshold, routing order, token binding,
edit loop, claim rule) so the logic is executable and testable without
any account. Remaining known divergences are listed under Limitations.

```bash
python3 -m app.run_demo        # contract doubles + webhook: approve/edit/duplicate/spam/injection
python3 -m tests.run_all       # 82 tests + report (test-report.md/.json)
python3 verify_workflow.py     # 513 static checks on the workflow JSON
node tests/run_code_nodes.js   # executes the real n8n Code-node JS (74 cases)
python3 -m app.simulate        # keyword simulation (NOT Claude accuracy)
```

## Input and caller outcomes

```json
{ "message": "Hi, I was charged twice for my subscription. Can you check?",
  "sender": "customer@example.com", "channel": "email",
  "message_id": "example-001" }
```

Required: `message` (or `text`), `sender`. Optional: `channel`
(defaults `unknown`, slugified), `message_id` (string or integer;
strongly recommended — see Idempotency), `X-Correlation-Id` header
(accepted only if `^[A-Za-z0-9._-]{1,64}$` and then **stored hashed**
— `corr_` + SHA-256 prefix, returned to the caller — so a phone or
national ID in that header never lands in logs/audit/Sheets/Telegram;
anything else is replaced). Unknown fields are ignored.

| Outcome | HTTP | Stored | Body |
|---|---|---|---|
| Accepted for triage | 202 | `Messages` row, `final_status=received` | `{"status":"accepted_for_triage","message_ref":"msg_…"}` |
| Duplicate delivery | 200 | Audit row in `Duplicates`; original untouched | `{"status":"duplicate","message_ref":"msg_…"}` |
| Rejected | 400 | Audit row in `Rejected` with error codes | `{"status":"rejected","errors":["empty_message",…]}` |
| Unauthorized | 401 | Nothing | Missing/wrong secret header (reference; n8n Header Auth likewise) |
| Payload too large | 413 | Nothing | Reference body >128 KB; n8n post-parse guard 64k code points, byte cap at proxy |
| Service unavailable | 503 | Storage unconfirmed; DLQ + ops alert attempted | `{"status":"service_unavailable","retryable":true}` — safe to retry |

**Final statuses** (each queue cause countable in the sheet):
`spam_logged_no_reply`, `needs_human_review_invalid_model_output`,
`needs_human_review_low_confidence`,
`needs_human_review_injection_suspected`,
`needs_human_review_draft_safety_flag`, `needs_human_review_api_error`,
`needs_human_review_approval_not_configured`,
`needs_human_review_model_not_configured`,
`needs_human_review_approval_request_failed`,
`needs_human_review_edit_limit`, `awaiting_approval`,
`edit_requested_awaiting_draft`, `rejected_not_sent`,
`invalid_approval_token_not_sent`, `expired_or_invalid_decision_not_sent`,
`send_claimed`, `send_failed_needs_human`, `approved_sent`
(`approved_sent_placeholder` in n8n until your channel node is wired).

**Model output contract** (validated in code, never trusted; `docs/prompts.md`):

```json
{ "category": "sales|support|billing|urgent|spam",
  "priority": "low|normal|high|urgent", "draft_reply": "string (empty for spam)",
  "human_approval_required": true, "needs_human_review": true,
  "confidence": 0.0, "reason": "one short sentence" }
```

Routing order is deliberate: invalid output → injection suspected →
confidence < **0.70** → confident spam (log only) → draft safety flag →
approval. Injection and low confidence are checked **before** spam, so a
doubtful or instruction-carrying message can never be silently dropped.
The draft scan runs on a normalized copy (Persian/Arabic-Indic/fullwidth
digits, ZWNJ/ZWJ separators, Arabic ي/ك), so a price or phone number
written with Persian digits or ZWNJ separators (۵۰۰ دلار,
۰۹۱۲‌۳۴۵‌۶۷۸۹) cannot slip past Latin-only patterns. It also queues
credential solicitation (password/OTP/card/CVV, English + Persian),
links incl. short/obfuscated forms (`bit.ly/…`, `t.me/…`, `example[.]com`,
`example。com`, any `label.tld`), emails, money in تومان/ریال/دلار/یورو/
پوند/درهم (digits or words), phone-like sequences (incl. word-written),
and outcome promises (`refund is assured`, `100% money-back`,
قطعاً پولتان بازپرداخت می‌شود). Still a pattern net, not a proof.

## Human approval and the edit loop — exact scope

- The only path to the send node is: valid model output → route
  `approval` → approval secret configured → approval request delivered →
  human clicks **Approve** with the correct **decision-bound** token
  (each button's token binds message + revision + exact draft + that
  decision, so an Edit token cannot approve) → log-row
  claim check passes → claim written → send. `verify_workflow.py` checks
  the connection graph for exactly this (single inbound edge into send).
- **Edit** opens a form for the rewritten draft. The edited text passes
  the **same safety scan** as model drafts; a clean edit bumps the
  revision, mints a fresh token bound to the new draft, and is
  **re-shown for Approve/Edit/Reject** — nothing sends until the human
  approves the exact new text. Unsafe/invalid edits and the 3-revision
  cap go to the human queue. Reject and the 72-hour expiry send nothing
  and are logged with distinct statuses. **A wrong/missing token never
  finalizes the approval:** in the reference it is a 403 no-op (attempt
  counted/logged, state unchanged, the legitimate click still works);
  in n8n, where the Wait resume URL is single-use, it re-shows fresh
  buttons in the private ops chat (new resume URL), capped at 3
  attempts, then logs `invalid_approval_token_not_sent` for manual
  handling. Tokens expire after 72 hours in both. In the reference the
  button link is GET-confirmation-only — nothing changes until the
  confirmation form POSTs — so a link scanner/prefetcher decides
  nothing; n8n's resume URL is a GET, which is exactly why the
  wrong-token re-show exists there.
- Approval/edit links are **bearer links** (Wait resume URL / form URL +
  token). Private ops chat only; never forward — anyone holding a link
  can decide. The complete draft is always shown (1,200-char contract
  cap = display cap, no unseen tail); customer-message truncation in the
  alert is labeled. Billing/urgent drafts still get buttons, flagged
  `needs_human_review`, because the draft is acknowledgment-only.
- **Send claim anti-duplicate:** the claim (`send_claimed`) is written
  before the send node runs, under lock in the reference (tested: 10
  concurrent approvals → 1 send). A replayed click on a finalized row
  decides nothing. A failed/unconfirmed send becomes
  `send_failed_needs_human` and is **never auto-replayed** — check the
  channel before any manual resend.

## Idempotency, dedupe — and the race note

```
message_key = SHA-256(channel | lowercase sender | "id:" + message_id)
              or, without message_id, SHA-256(channel | sender | "content:" + SHA-256(message))
message_ref = "msg_" + first 12 hex chars of message_key
```

Sequential repeat deliveries are answered `duplicate` — never
re-classified, re-approved, or re-sent (tested concurrently in the
reference: 10 simultaneous deliveries → 1 accepted, 9 duplicate, 1
approval). Without `message_id`, identical content from the same sender
is treated as the same message indefinitely, so send `message_id`
whenever your channel provides one. **Race note:** Google Sheets has no
unique constraint and the n8n path is lookup-then-write, so two *truly
simultaneous* deliveries could both pass the lookup; append-or-update
matched on `message_key` narrows but cannot close the window. The
reference closes it within one process (lock around check-and-insert).
For a hard guarantee at volume, move dedupe/claim to a database with a
unique index — roadmap item, not a hidden flaw. Telegram/channel send
APIs generally have no idempotency key: the reference sends an
`Idempotency-Key: message_key:revision` header for channels that support
it (tested with a lost response: one delivery); where unsupported, the
claim row is the record to check before resending.

## Storage, audit trail, structured logs

Tabs (header row = exactly these columns; every write cell format
**RAW**, so `=`-looking text stays text and `+` prefixes survive):

| Tab | Columns |
|---|---|
| `Messages` | `received_at, message_key, message_ref, message_id, channel, sender_masked, language, category, priority, confidence, needs_human_review, injection_suspected, final_status, draft_reply, message_excerpt_redacted, reason, model, updated_at, correlation_id, revision` |
| `Rejected` | `received_at, channel, sender_masked, errors, message_excerpt_redacted` |
| `Duplicates` | `received_at, message_key, message_ref, channel, sender_masked, duplicate_reason, message_excerpt_redacted, correlation_id, revision` |
| `Errors` | `received_at, workflow, node, error_message, execution_id` |
| `DLQ` | `queued_at, dlq_id, stage, correlation_id, message_ref, message_key, payload_json, error_message, attempts, status, last_attempt_at, last_error` |

Sender is stored masked (`c***@***` — domain not kept, it identifies small companies), excerpt PII-redacted and
capped at 500 code points, model `reason` redacted before storage. The
complete draft (≤1,200 chars) is stored deliberately — the log proves
exactly what was approved or held — so treat the sheet as
customer-facing text and set retention. **Structured logs and the audit
trail carry hashed correlation ID, message ref, status, category,
confidence, revision, and draft hash only — no message text, sender,
or draft** (tested). DLQ `payload_json` does contain the intake payload
(replay needs it): protect and purge it like inbox data. Workflow
settings save **no** execution data (`saveDataSuccessExecution: none`,
`saveDataErrorExecution: none`) so raw message/sender/draft/token node
state is not retained in n8n; the redacted error workflow (Errors tab +
Telegram) is the failure record — confirm at live trial that the error
workflow still fires with saving off in your n8n version.

## Resilience design

| Mechanism | n8n workflows | Reference implementation |
|---|---|---|
| Retry | Sheets/Telegram ×3 fixed 2 s, Claude ×3 fixed 5 s (native n8n retry: no backoff/jitter, no Retry-After, retries 4xx) | Exponential backoff + **full jitter**, capped, honours `Retry-After`, 4xx (except 429) not retried |
| Model/API failure | Error output → DLQ row + human review queue (`needs_human_review_api_error`) with error kind | Same fallback queue + DLQ; caller already has the 202 |
| DLQ | `DLQ` tab rows (unique `dlq_id`) on model/storage/approval/audit failures; replay planner (backoff + deterministic jitter from `last_attempt_at`) → classifier → row update (`done`/`dead`/requeue, attempts+1), max 5 then `dead`; `workflow:error` and send-stage rows never replayed | In-memory DLQ, `process_dlq()` with same backoff/cap; send-stage entries go `dead` for a human, never auto-resent; per-entry claiming makes concurrent replay calls replay an entry once (tested) |
| Timeout | Claude 60 s; Wait limits 72 h (approval + edit form) | Per-attempt downstream timeout (default 10 s, configurable) |
| Health/report | Hourly: DLQ queued >1h, dead 24h, ≥5 errors/h → alert; daily 09:00 UTC counts | `GET /health`, `/internal/report`, `/internal/dlq`, `/internal/audit` (auth) |
| Logging | Structured PII-free JSON log lines in Validate / DLQ-build / edit-validate nodes | Structured logs + audit trail with correlation IDs (tested no PII) |

Replay semantics, stated plainly: replaying a `model_api` /
`telegram_approval` / audit DLQ row re-POSTs the intake payload to the
main webhook; dedupe answers `duplicate` if the message is already
stored, so replay **resolves the DLQ row without creating a second
approval or send** — the human-queue entry created at failure time
remains the action item. If Sheets itself is down, the Sheets-hosted DLQ
cannot capture either; the ops alert + caller 503 retry are the safety
net. A DLQ outside Sheets (queue/DB) is the production upgrade.

## Security and privacy

- **Header Auth ships enabled** on the webhook. A browser form cannot
  hold a secret, so channel/backend adapter → webhook with the secret
  header is the supported shape. Without it, anyone who learns the URL
  can spend your Claude quota and inject messages.
- The Claude key lives in an n8n Header Auth credential (`x-api-key`),
  never in the workflow file. `APPROVAL_SECRET` (Prepare Approval node)
  and `CLAUDE_MODEL` (Build Claude Request) ship as placeholders with
  **fail-safe guards**: unconfigured secret → no buttons, human queue;
  unconfigured model → no API call, human queue. Treat workflow exports
  as sensitive once the secret is set; rotate if an export leaks.
- **Prompt injection** is layered, none claimed sufficient alone: message
  delimited and labeled untrusted, delimiter break-out escaped,
  English/Persian pre-screen (incl. roleplay framing and long
  base64-looking blobs) routes to a human whatever the model returns,
  draft safety scan, and human approval of every send. It is a pattern
  net: encoded/inventive phrasing can pass; false positives cost manual
  handling, deliberately.
- **PII:** sender is never sent to the model and is stored masked
  (domain dropped); message text sent to the model and stored as excerpt
  is pattern-redacted (email incl. obfuscated `[at]` forms, links incl.
  bare/obfuscated domains with paths, IBAN any case, phone/long digits
  in Latin/Persian/Arabic-Indic/fullwidth digits incl. ZWNJ-separated)
  by default. Error-workflow text is redacted with the same net before
  Sheets/DLQ/Telegram, and caller correlation IDs are stored hashed.
  Redaction is best-effort — names and word-written addresses can pass.
  The original message appears only in the private ops approval chat.
  Decide retention for sheet, chat, and DLQ payloads before going live.
- No real credentials, chat IDs, or personal data anywhere in this package.

## Activation checklist (≈15 minutes after accounts/adapter exist)

| Min | Step |
|---|---|
| 0–2 | Create the spreadsheet with the 5 tabs and exact headers above. Create a Telegram bot (@BotFather), add it to your **private** ops chat, note the chat ID. |
| 2–5 | In n8n, import `01`, `02`, `03` (⋯ → Import from File). Do **not** activate yet. Replace every `REPLACE_ME` (01: spreadsheet ×19, chat ×8, credentials ×29, `CLAUDE_MODEL`, `APPROVAL_SECRET` 16+ chars, webhook ID; 02/03 likewise) and select real credentials (Sheets OAuth, Telegram bot, webhook header secret, Claude `x-api-key` header). If import complains about webhook/node IDs, regenerate them. |
| 5–7 | In workflows 01 and 03: Settings → Error Workflow = `02 Error + DLQ`. Never point a workflow at itself. Replace `Send Approved Reply (PLACEHOLDER)` with your channel node, downstream of the claim, mapping the approved draft + original sender; set its retry policy deliberately. |
| 7–9 | Configure your channel adapter to POST JSON to the production webhook URL with the secret header and `message_id`; body-size byte cap at the adapter/proxy. Open both Wait nodes and confirm **Limit Wait Time = 72 hours** and the edit form field; confirm `$execution.resumeFormUrl` renders in the edit-link button on your n8n version. |
| 9–13 | Activate 01 and 03. Live-test: sales (buttons → Approve → sent once), billing (flagged), confident spam (log only), doubtful/low-confidence spam (human queue), injection attempt (human queue), duplicate delivery (`duplicate`, no second buttons), Edit → submit rewrite → re-shown → Approve (only edited text sent), wrong-token click (nothing sent, fresh buttons re-shown, legitimate Approve still works), missing secret header (rejected), formula-looking draft text (stored as text, RAW). |
| 13–14 | Force one failure (temporarily wrong Claude credential in a copy) and confirm human queue + DLQ row + alert. Run the daily-report workflow manually. |
| 14–15 | Decide retention/access for sheet, ops chat, DLQ payloads. Only then enable DLQ replay in 02 — HTTP node **and both Update DLQ Row nodes together** — after verifying one replayed row is marked `done` and creates no second approval/send. |

Local demo first (no accounts): `python3 -m app.run_demo` spins up contract double
Claude/Telegram/send plus the webhook and runs sales approval,
edit → re-show → approve, duplicate, doubtful spam, injection, and
confident spam, then prints the report, DLQ depth, and audit events.

## Configuration (reference implementation)

Copy `.env.example`; no real secrets in the repo. Key variables:
`INBOX_WEBHOOK_SECRET`, `APPROVAL_SECRET`, `CLAUDE_MODEL`,
`CLAUDE_API_KEY`, `CLAUDE_BASE_URL`, `TELEGRAM_BASE_URL`, `SEND_BASE_URL`,
`TELEGRAM_CHAT_ID`, `APPROVAL_BASE_URL`, `DOWNSTREAM_TIMEOUT_S`,
`MAX_ATTEMPTS`, `PORT`. Note: the reference Telegram/send clients expect
a thin adapter API (`/telegram/sendMessage`, `/send/reply` shapes the
contract doubles implement) — no such adapter ships; env vars alone do not connect
it to real Telegram or a real channel. The Claude client uses the
documented Messages API shape.

## Local tests — what the numbers mean

- **82 Python tests** drive the real reference service over HTTP against
  Claude/Telegram/send contract doubles with failure injection: transient
  503s, 429 + Retry-After, auth error (not retried), malformed model
  output, unconfigured model/secret fail-safes, Telegram failure → DLQ,
  send failure → claim held + never auto-replayed, lost send response +
  idempotency key → one delivery, 10 concurrent approvals → 1 send,
  10 concurrent duplicates → 1 approval, wrong-token/GET-prefetch/
  edit-token/expired-token no-ops then legitimate click, DLQ
  replay/backoff/cap + concurrent-replay claiming, edit revision limit,
  oversized payload. Load: 240 messages / 20 clients /
  0 errors (contract doubles only).
- **74 Code-node cases** execute the actual JavaScript from the workflow
  files (not a re-implementation): routing order, threshold boundary,
  draft-safety/injection/redaction bypass regressions, per-decision
  tokens, wrong-token re-show, edit → re-show → approve → claim with
  multi-run histories, DLQ planner/classifier, error redaction, ops
  report/health.
- **Keyword simulation (36 messages)** is a transparent rule classifier
  over hand-written fixtures: category 33/36, priority 35/36, with the
  three misses kept deliberately (confirmation-email mentioning payment,
  ambiguous information request, single-admin lockout with payroll
  deadline). **This is not a live Claude test** — messages and rules were
  written together, so it sanity-checks the harness and category
  boundaries, nothing more. Live accuracy must be measured on your own
  anonymized inbox during the trial.
- `verify_workflow.py` fails (exit 1) on structural/parameter drift;
  513/513 currently pass. It cannot prove live import — see Limitations.

## Limitations — live vs contract double, stated plainly

- **Contract-tested, not live-proven.** Logic, routing, edit loop, retries,
  DLQ, concurrency, and load are tested in the local test environment. n8n import,
  real Claude behavior (prompt quality, accuracy, latency, cost), real
  Sheets/Telegram behavior (RAW + filtered lookup + append-or-update
  parameters, inline-keyboard resume URLs, Wait form resume +
  `$execution.resumeFormUrl`, 72-hour limits, Header Auth enforcement)
  are **not** yet proven — they are the explicit live-trial checklist.
  If a node shape differs in your n8n version, the fix is local to that
  node; the Code-node logic is the tested part.
- **The send step is a placeholder** in n8n and an adapter-shaped contract double in
  the reference. `approved_sent` proves the approved draft passed the
  claim gate, not that a customer received anything.
- **Sheets-scale limits and race scope** are stated under Idempotency;
  concurrent approvers and high volume want a database-backed queue with
  unique constraints. Sheets quotas make this a small-to-medium-volume
  design (plan a move once `Messages` passes the low thousands of rows).
- **Redaction, injection pre-screen, and draft scan are pattern-based.**
  They cover Persian/Arabic-Indic digits, obfuscated links/emails, and
  common word-written amounts, but encoded or inventive phrasing can
  pass. The human approval step — complete draft in front of the human —
  is the control that matters.
- **DLQ replay ships disabled** on purpose; enabling it without the
  mark-`done` verification could re-notify. Planner/classifier/update
  wiring is proven by Code-node execution + static verifier, not a live
  n8n run. Sheets-hosted DLQ capture is correlated with a Sheets outage
  (ops alert + caller retry are the safety net).
- **Known reference/n8n divergences:** retry policy (reference backoff +
  jitter + Retry-After + no-4xx-retry vs n8n fixed retry); 413 byte cap
  (reference) vs post-parse code-point guard (n8n); reference triage runs
  inline before the 202 body is returned (n8n answers then continues);
  reference DLQ/audit/store are in-memory (lost on restart; dedupe state
  with them), n8n persists in Sheets; reference edit submission is an
  HTTP endpoint, n8n uses the Wait form; reference decisions are
  POST-only behind a GET confirmation page, n8n resume links are GET
  with wrong-token re-show instead; reference tokens are HMAC, n8n
  tokens are a keyed SHA-256 with the same binding.
- The demo video is an animated explainer with synthetic narration — not
  a screen recording and not a client result.

## Roadmap

1. Live trial on real accounts (import, RAW/lookup/Wait-form/resume-URL
   verification, auth, forced-failure DLQ check, real channel send node)
   and a live screen recording to replace the animated demo.
2. Measure Claude accuracy/cost on the client's anonymized inbox; tune
   categories, threshold, and draft rules from that data, not fixtures.
3. Database-backed queue with unique `message_key`/claim constraints when
   volume or concurrent approvers demand it; DLQ outside Sheets.
4. Slack/email approval variants (same resume-URL + token pattern;
   email links not recommended), per-channel draft templates, SLA timers
   on the human queue, signed webhooks (HMAC + timestamp) for multi-source
   intake.

## Files

| Path | Contents |
|---|---|
| `workflow/01-inbox-triage-main.json` | Main triage + approval/edit loop (69 nodes) |
| `workflow/02-error-dlq.json` | Error workflow + DLQ replay lifecycle (16 nodes, replay + update nodes disabled) |
| `workflow/03-ops-daily-health.json` | Daily report + hourly health (15 nodes) |
| `app/core.py` | Validation, redaction, injection screen, contract/routing, edit loop, claim, DLQ, audit/logs, report |
| `app/clients.py` | Claude/Telegram/send HTTP clients (retry, backoff+jitter, Retry-After) |
| `app/mocks.py` | Claude/Telegram/send contract doubles with failure injection |
| `app/simulate.py` | Keyword-rule simulation (explicitly NOT Claude accuracy) |
| `app/server.py` | Webhook server (`/webhook/inbox`, `/approval/*`, `/health`, `/internal/*`) |
| `app/run_demo.py` | One-command local demo |
| `tests/` | Unit / integration / failure / load suites + Code-node JS harness (executed directly) |
| `test-report.md` / `.json` | Executed test results with numbers |
| `verify_workflow.py` | 513 static checks on the workflow files |
| `fixtures/messages.json` | 36 hand-written simulation messages (fictional) |
| `.env.example` | Configuration template, no secrets |
| `docs/prompts.md` | System prompt, user template, output contract, tuning |
| `docs/architecture.png` / `.svg` | Architecture diagram |
| `docs/cover.png` | Cover image |
| `docs/demo.mp4` / `demo.srt` / `demo.vtt` / `demo-script.md` | Narrated animated demo + captions + script |
| `docs/ops-runbook.md` | What to do when an alert fires |
| `docs/sop-one-page.md` | One-page SOP: daily routine, breakage table, non-negotiable rules |
| `docs/loom-script-90s.md` | 90-second Loom demo script (to be recorded; no recording yet) |
| `docs/make-zapier-transfer.md` | Make/Zapier rebuild map — explicitly not live-tested |
| `docs/build_assets.py` | Regenerates diagram + cover (`--video` also rebuilds the demo; needs Pillow, ffmpeg and a TTS CLI via `TTS_CLI`) |
| `.gitignore` / `.github/workflows/tests.yml` | Secret/state exclusions + CI test workflow (not yet run on GitHub) |
| `prompt-log.md` | Asset provenance + SHA-256 |
