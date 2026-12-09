# Remote agent runner

Use `HttpRunner(url, secret)` in place of a local runner to call an agent
over HTTPS. Load the endpoint and signing secret from your configuration.

G2Chat POSTs UTF-8 JSON containing `turn_id`, `thread_id`, `wa_id`,
`window_open`, `now`, and an ordered `messages` array. Each message has
`id`, `kind`, `text`, `media_id`, and `timestamp`. Date and time
values are ISO 8601 UTC timestamps. Raw Meta envelopes are omitted.

Check `X-Wagent-Signature-256` against `sha256=<hex digest>` using
HMAC-SHA256 of the raw body with the shared secret and a constant-time
comparison. The `Idempotency-Key` header equals `turn_id`. Persist the turn
result under that key so retries return the same result without repeating
side effects. The receiving service is responsible for access controls and
handling phone IDs and conversation content appropriately.

Return a successful HTTP response with a JSON object containing optional
`text`, `handoff`, and `meta` fields.

```json
{"text": "Your order has shipped.", "handoff": false}
```

Return `{"handoff": true}` to request human takeover. A network error, an
unsuccessful status, or an invalid reply is treated as an agent failure and
uses G2Chat's bounded turn retry policy.
