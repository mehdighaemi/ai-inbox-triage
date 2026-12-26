# Demo script — AI Inbox Triage

Animated explainer with synthetic English voice-over, burned captions +
`demo.srt`/`demo.vtt`, loudness normalized to −14 LUFS. **Not a screen recording**
and not a client result; a live recording replaces it after the trial
setup on real accounts.

| # | Scene | Narration |
|---|---|---|
| 1 | The problem | Fully automatic AI replies are risky. A model can invent a price, promise a refund, or follow hidden instructions. |
| 2 | Intake | So this workflow automates sorting and drafting, and keeps a human as the only sender. Messages are authenticated, deduplicated, redacted, and screened for prompt injection. |
| 3 | Classification | Claude classifies and drafts, but code decides: a strict JSON contract, a confidence threshold of zero point seven, and a draft safety scan that reads Persian digits. |
| 4 | Doubtful spam | Doubtful spam is never auto-deleted. Low confidence or suspected injection goes to a human queue. Only confident spam is logged without a reply. |
| 5 | Human approval | Clean drafts arrive in Telegram with Approve, Edit, and Reject. Edit rewrites, re-scans, and re-shows the draft. A send claim blocks duplicates. |
| 6 | Failure handling | When a service fails, retries with backoff, a fallback queue, and a dead-letter queue keep every message accounted for. |
| 7 | The package | Three n8n workflow JSON files, live import not yet tested, plus a tested local reference with eighty-two tests. Connect your inbox, sheet, Telegram, and Claude key: drafted by AI, sent by a human. |

Optional live-recording script (paid trial): send one sales, one billing,
one confident spam, one doubtful spam, one injection attempt, and one
duplicate; approve one, edit one and re-approve, reject one; then force
a Claude failure and show the human queue + DLQ row.
