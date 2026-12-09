# Live WhatsApp release test

Use Meta's test business number and a test recipient you control. The
bundled order-status example uses sample data and does not need a model key.

## Set up Meta and G2Chat

1. Create a Meta developer app with the WhatsApp use case. In the WhatsApp
   API setup panel select the test business number, register your own WhatsApp
   number as a test recipient, and complete the recipient verification.
   Record the test **Phone Number ID**, WhatsApp Business Account ID, and
   test access token. See [Meta's Cloud API walkthrough](https://developers.facebook.com/documentation/business-messaging/whatsapp/get-started/).
2. Install G2Chat from this checkout with `python -m pip install .`. Run
   `g2chat init` in a new directory and set `WA_PHONE_ID`, `WA_WABA_ID`, and
   `WA_TOKEN` in the generated `.env`. Copy the app secret from Meta's app
   settings into `WA_APP_SECRET`. Choose a random `WA_VERIFY_TOKEN` that you
   will also enter when registering the callback. Keep `.env` private.
3. From the starter directory, run these commands.

   ```sh
   g2chat migrate
   uvicorn app:app --host 127.0.0.1 --port 8000 --no-access-log
   ```

4. In a separate terminal run
   `cloudflared tunnel --url http://127.0.0.1:8000` and copy its temporary
   HTTPS address. Set `WA_CALLBACK_URL` in `.env` to that address with
   `/webhook` appended. Refer to [Cloudflare's Quick Tunnel guide](https://developers.cloudflare.com/tunnel/get-started/quick-tunnels/).
5. Register the full callback URL in Meta's WhatsApp webhook configuration.
   Enter the same verification token from `.env`, verify the callback, and
   subscribe to the `messages` field on the WhatsApp Business Account. Run
   `g2chat doctor` from the starter directory while the server and tunnel
   are running.

## Verify on your phone

- Send **Where is order 1001?** to the Meta test number. Expect exactly one
  WhatsApp reply saying the sample order has shipped.
- Stop and restart Uvicorn in the same directory, keeping the SQLite file and
  tunnel. Send **When will it arrive?** and confirm the graph remembers order
  1001.
- To test takeover, set a private `ADMIN_API_KEY` in `.env`, restart G2Chat,
  and send **human**. Check that the conversation appears in human mode. Send
  an operator reply, retry it with the same idempotency key, confirm that only
  one reply arrives, then resume the bot through the [operator API](handoff.md).

Record the date, tested commit, reply and restart results, plus any errors
with credentials and phone IDs removed. Stop the server and tunnel when done.

## Prepare a release

After the live test passes and both CI versions are green, confirm that
`g2chat` is available on PyPI. Set up the `pypi` GitHub environment
and register `release.yml` as a PyPI Trusted Publisher for that environment.
A maintainer can then tag the tested commit `v0.1.0`.
See [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/).
