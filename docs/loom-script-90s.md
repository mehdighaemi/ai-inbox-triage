# Loom demo script — 90 seconds (English, to be recorded by Mehdi)

> Script only — no recording exists yet. Record screen + face cam, show
> the demo terminal and the architecture diagram. Say the honest status
> line out loud; do not skip it. The animated `demo.mp4` is a separate
> explainer, not this recording.

**0:00–0:10 — Hook.**
"This is my AI Inbox Triage. Claude classifies each message and drafts
a reply — but a human approves every send. Nothing auto-sends, ever."
*(Show cover / architecture diagram.)*

**0:10–0:35 — Live local demo.**
"Here is the runnable reference with Claude/Telegram contract doubles."
*(Run `python3 -m app.run_demo`.)*
"A sales message: PII redacted, injection-screened, classified,
drafted — and I get Approve, Edit, Reject buttons. Edit loops through
a safety scan and comes back for a fresh decision. A doubtful spam
message: queued for a human, never auto-deleted. An injection attempt:
held, not drafted."

**0:35–0:58 — The engineering.**
"Three things employers ask about. One: the model contract — Claude
must return strict JSON, validated in code; invalid output goes to a
human, never to the customer. Two: confidence — below the threshold,
or any safety flag, means human review plus a dead-letter queue.
Three: sending — a send is never auto-retried, because a retry could
double-send; a human checks the channel first."

**0:58–1:15 — Evidence.**
"Eighty-two local tests pass, including failure injection. The n8n
Code-node JavaScript is executed directly, 74 cases, and a verifier
runs 513 checks on the workflow JSON. I claim no model accuracy —
that needs your live inbox."
*(Show test-report.md + workflow files.)*

**1:15–1:30 — Honest close.**
"Honest status: reference implementation, contract-tested locally, not yet live on a
real inbox or Claude key. Step one of a paid trial is connecting one
of your inboxes and running these same cases live together. If that
sounds useful, I would love to do it."
