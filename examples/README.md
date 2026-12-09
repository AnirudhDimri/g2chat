# Examples

Run these commands from the repository root after configuring `.env` and
applying migrations with `uv run g2chat migrate`.

| Example | Command |
| --- | --- |
| Order status with conversation memory and human escalation | `uv run uvicorn examples.order_status.app:app --no-access-log` |
| Clinic booking conversation with a mock model | `uv run uvicorn examples.clinic_booking.app:app --no-access-log` |

Use `uv run g2chat dev` to try the order-status example offline.
See the [live test guide](../docs/guides/whatsapp-live-test.md) for Meta setup.
