# Configuration

G2Chat reads environment variables and the `.env` file in your working
directory. Environment variables take precedence.

| Variable | Default or use |
| --- | --- |
| `WA_PHONE_ID` | Required Meta business phone number ID. |
| `WA_APP_SECRET` | Required secret for validating signed Meta webhooks. |
| `WA_VERIFY_TOKEN` | Required token you choose and enter in the Meta webhook setup. |
| `WA_TOKEN` | Required when a runner is enabled. |
| `WA_APP_ID` | Optional Meta app ID. |
| `WA_WABA_ID` | Required for template fallback. |
| `WA_API_VERSION` | `v26.0`. |
| `WA_CALLBACK_URL` | Full public callback URL used by `g2chat doctor`. |
| `WEBHOOK_PATH` | `/webhook`. |
| `DATABASE_URL` | `sqlite+aiosqlite:///./wagent.db`. Install the `postgres` extra for `postgresql+asyncpg://...`. |
| `ADMIN_API_KEY` | Optional bearer key for the admin API. |
| `LOG_SALT` | Optional secret for pseudonymizing phone IDs in logs. |
| `LEASE_SECONDS` | `120`. Must exceed both operation timeouts. |
| `RUNNER_TIMEOUT_SECONDS` | `60`. |
| `SEND_TIMEOUT_SECONDS` | `20`. |
| `MAX_ATTEMPTS` | `3` agent attempts. |
| `SEND_MAX_ATTEMPTS` | `3` safe send or handoff notification attempts. |
| `RETRY_BACKOFF_SECONDS` | `1` initial backoff. |
| `WORKER_POLL_SECONDS` | `0.1`. |
| `WORKER_CONCURRENCY` | `8`. |
| `OUT_OF_WINDOW_POLICY` | `drop` or `template`. |
| `FALLBACK_TEMPLATE_NAME` | Approved template name when using template fallback. |
| `FALLBACK_TEMPLATE_LANG` | `en_US`. |
| `DEBOUNCE_MS` / `MAX_DEBOUNCE_MS` | `1500` / `5000`. |
| `RATE_LIMIT_TURNS_PER_MIN` | `6`. |
| `DAILY_OUTBOUND_CAP_PER_USER` | `50`. |
| `PAUSE_ALL` | `false`. |
| `OPT_OUT_KEYWORDS` | `STOP,UNSUBSCRIBE`. |
| `HANDOFF_KEYWORDS` | Empty by default. Comma-separated exact matches. |
| `HANDOFF_WEBHOOK_URL` / `HANDOFF_WEBHOOK_SECRET` | Optional notification endpoint and its signing secret. |
| `RETENTION_DAYS` / `RETENTION_INTERVAL_SECONDS` | `30` / `3600`. |

Use `g2chat migrate` to bring the configured database to the latest revision.
`g2chat doctor` checks that the schema is ready, the Meta token can read the
configured phone number, the optional public callback completes the challenge,
and the configured fallback template is approved. These checks do not send a
WhatsApp message.
