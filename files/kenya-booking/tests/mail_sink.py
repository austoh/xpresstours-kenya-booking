"""Local SMTP sink for testing booking alerts.

    python tests/mail_sink.py          # listens on 127.0.0.1:1025
    # then run the app with:
    #   NOTIFY_EMAIL=owner@example.com SMTP_HOST=127.0.0.1 SMTP_PORT=1025 SMTP_TLS=none
    # and read what arrived in /tmp/mail/
"""

import asyncio
import pathlib

from aiosmtpd.controller import Controller

OUTPUT = pathlib.Path("/tmp/mail")


class Sink:
    async def handle_DATA(self, server, session, envelope):
        OUTPUT.mkdir(parents=True, exist_ok=True)
        existing = sorted(OUTPUT.glob("msg*.eml"))
        target = OUTPUT / f"msg{len(existing) + 1}.eml"
        target.write_bytes(envelope.content)
        print(f"received -> {target}", flush=True)
        return "250 Message accepted for delivery"


if __name__ == "__main__":
    controller = Controller(Sink(), hostname="127.0.0.1", port=1025)
    controller.start()
    print("mail sink listening on 127.0.0.1:1025", flush=True)
    try:
        asyncio.get_event_loop().run_forever()
    except KeyboardInterrupt:
        controller.stop()
