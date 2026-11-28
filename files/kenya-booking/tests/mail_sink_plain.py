"""Dependency-free SMTP sink, for checking what a booking actually sends.

    python tests/mail_sink_plain.py            # listens on 127.0.0.1:1025
    # run the site with:
    #   SMTP_HOST=127.0.0.1 SMTP_PORT=1025 SMTP_TLS=none SMTP_USER=test \
    #   SMTP_PASSWORD=test-pass NOTIFY_EMAIL=team@example.com python app.py
    # messages land in /tmp/mailtest/msg1.eml, msg2.eml, ...

Unlike mail_sink.py this needs nothing beyond the standard library, so it works
on any machine that can already run the site.
"""

import itertools
import pathlib
import socketserver

OUT = pathlib.Path("/tmp/mailtest")
OUT.mkdir(parents=True, exist_ok=True)
COUNT = itertools.count(1)


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        def reply(text):
            self.wfile.write((text + "\r\n").encode())
            self.wfile.flush()

        reply("220 localhost ESMTP sink")
        in_data = False
        buffer = b""
        while True:
            line = self.rfile.readline()
            if not line:
                break
            if in_data:
                if line.strip() == b".":
                    in_data = False
                    number = next(COUNT)
                    (OUT / f"msg{number}.eml").write_bytes(buffer)
                    buffer = b""
                    print(f"received -> {OUT}/msg{number}.eml", flush=True)
                    reply("250 OK queued")
                else:
                    buffer += line
                continue
            command = line.decode("utf-8", "replace").strip().upper()
            if command.startswith("EHLO"):
                reply("250-localhost")
                reply("250 8BITMIME")
            elif command.startswith("HELO"):
                reply("250 localhost")
            elif command.startswith("DATA"):
                in_data = True
                reply("354 End data with <CR><LF>.<CR><LF>")
            elif command.startswith("QUIT"):
                reply("221 Bye")
                break
            elif command.startswith("RSET"):
                reply("250 OK")
            else:
                reply("250 OK")


if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    server = socketserver.ThreadingTCPServer(("127.0.0.1", 1025), Handler)
    print("mail sink listening on 127.0.0.1:1025", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()
