# Test report (executed locally, Claude/Telegram/send contract doubles)

**82/82 Python tests passed** (0 failures, 0 errors).

| Suite | Passed | Total | Seconds |
|---|---|---|---|
| unit | 43 | 43 | 0.11 |
| integration | 20 | 20 | 1.59 |
| failure | 18 | 18 | 2.47 |
| load | 1 | 1 | 3.25 |

## Light load (local mocks, not a production capacity claim)

- 240 messages, 20 concurrent clients
- awaiting_approval 240, errors 0
- 76.1 req/s, p50 36.2 ms, p95 1087.6 ms, p99 2102.9 ms

## n8n Code-node JavaScript (executed directly)

- Code-node cases: 74/74 passed

## Keyword simulation (NOT Claude accuracy)

- Category 33/36 (91.7%), priority 35/36 (97.2%), exact 33/36 over hand-written fixtures; rules and messages written together. This says nothing about Claude accuracy.

Local mocks only; n8n/docker not available on this machine (checked). Live Claude / n8n / Telegram / Sheets were NOT tested (no accounts/keys).
