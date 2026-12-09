# G2Chat

Connect a LangGraph agent to WhatsApp with durable message handling.

Start with the [offline quickstart](guides/quickstart.md), then connect your own
graph using the [live WhatsApp test](guides/whatsapp-live-test.md).

G2Chat verifies and durably stores inbound webhooks before acknowledging them.
It deduplicates inbound messages by WhatsApp message ID and processes each
conversation serially. Late arrivals can appear in a later turn. The worker
can rerun a turn after a failure, so application tools with side effects
should use the stable turn ID for idempotency.

G2Chat commits each outbound send attempt before contacting Meta. When
acceptance is ambiguous it waits for status evidence and avoids an automatic
resend. A Meta API acknowledgment records acceptance. Delivery is tracked
separately through status webhooks.

Meta handles business verification, display-name approval, template approval,
and per-message charges. Developers own prompts, model behavior, tool
correctness, and the deployment's data protection and messaging obligations.
