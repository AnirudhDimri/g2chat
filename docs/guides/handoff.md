# Human handoff

Run `uv run alembic upgrade head` before deploying M5.

Set `HANDOFF_KEYWORDS` to comma-separated exact messages such as `HUMAN,AGENT`.
Matching ignores case and surrounding whitespace. You can also return
`AgentReply(handoff=True)` from a custom runner or initiate handoff through
the admin API.

For LangGraph, import `escalate_to_human` from `g2chat.runners`, add it to
your model's bound tools and graph tool node, and instantiate
`LangGraphRunner(build_graph, escalation_tool=True)`. The tool takes a
`reason` string. G2Chat records the handoff source in the audit log.

G2Chat stores incoming messages in human mode and stops generating bot
replies. Takeover cancels queued bot output. An HTTP send that has already
started can still reach WhatsApp. Opt-out continues to apply in human mode.

## Operator API

Set `ADMIN_API_KEY` and send `Authorization: Bearer <key>`. The routes are
disabled when the key is empty.

| Method and path | Behavior |
| --- | --- |
| `GET /admin/conversations?mode=human&limit=50` | List conversations and their current mode. |
| `GET /admin/conversations/{id}/messages?limit=100` | Read the latest inbound and outbound messages in chronological order. |
| `POST /admin/conversations/{id}/handoff` | Switch to human mode. |
| `POST /admin/conversations/{id}/reply` | Queue a free-form reply with JSON fields `text` and `idempotency_key`. |
| `POST /admin/conversations/{id}/resume` | Return to bot mode after active inbound work drains. Retry a 409 after the worker finishes. |

A reply returns HTTP 202 with its outbox ID. Reuse the same key and text to
retry an API request. The same key with different text returns 409. Replies
require human mode and an open WhatsApp customer service window. At send
time G2Chat also checks opt-out, pause, the daily cap, and the window.
Use message history to check delivery status. Operator replies are recorded
in G2Chat's history. LangGraph resumes from its existing checkpoint.

## Notifications

Set `HANDOFF_WEBHOOK_URL` and `HANDOFF_WEBHOOK_SECRET` to enable notifications.
G2Chat sends a `handoff` event on entry to human mode and an `inbound` event
for each subsequent human-mode batch it processes. JSON fields are
`event_id`, `event`, `conversation_id`, `inbound_ids`, and `occurred_at`.

Verify `X-Wagent-Signature-256` as `sha256=<hex>` using HMAC-SHA256 over the
raw body and the configured secret. Use `Idempotency-Key` to ignore duplicate
deliveries. Network errors, HTTP 408, 429, and 5xx are retried using the
configured send-attempt limit and backoff. Later events can arrive while an
earlier event waits for a retry.
