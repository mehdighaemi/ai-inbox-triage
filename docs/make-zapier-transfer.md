# Make / Zapier transfer map

> ⚠️ **Not live-tested.** A rebuild map from the n8n reference design,
> written from the platforms' documented module/action shapes. No Make
> scenario or Zap was built or run for this sample. Verify every step
> in the builder during a paid trial. The n8n version is the proven one.

| Pipeline stage | n8n (this sample) | Make | Zapier |
|---|---|---|---|
| Intake | Webhook, Header Auth | Custom webhook + filter on secret header | Webhooks by Zapier (Catch Hook) + Filter |
| Validate/dedupe/redact/screen | Code nodes (JS) | Text functions + custom function/HTTP for full rules | Formatter + Code by Zapier (JS) |
| Claude classify+draft | HTTP node + contract validator Code node | HTTP module to Claude API, JSON parse, router on confidence | Webhooks POST to Claude API, Paths on confidence |
| Human approval | Telegram buttons + approval webhook, per-decision tokens | Telegram module + webhook scenario for callbacks; token check in filter/function | Telegram actions + Catch Hook Zap for callbacks; token check in Code step |
| Edit loop | Edit → safety scan → re-show | Extra router branch + re-send approval message | Extra Path + re-send; state kept in the sheet row |
| Send | Marked placeholder node (client channel) | Client channel module, single path, no auto-retry | Client channel action, single Path, no auto-retry |
| Error/DLQ | Error workflow + DLQ tab + replay | Error handler route → DLQ row; scheduled replay scenario | DLQ row via Paths + scheduled Zap (thinner error handling) |
| Ops | Daily report + health workflows | Scheduled scenarios | Schedule by Zapier + Telegram |

**Known transfer risks (verify live):** approval-callback state and
token handling, edit-loop re-show, exactly-one send path, contract
validation depth in no-code steps, DLQ replay marking. None observed
on Make/Zapier.
