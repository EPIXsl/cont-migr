"""Учебный HTTP API и проверки сети средствами стандартной библиотеки."""

import http.client
import json
import os
import signal
import socket
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

HOST = os.getenv("APP_HOST", "0.0.0.0")
PORT = int(os.getenv("APP_PORT", "8080"))
TLS_HOST = "tls-server"
TLS_PORT = 8443
CA_FILE = "/app/certs/ca.pem"
server = None


def probe_dns():
    try:
        addresses = sorted({x[4][0] for x in socket.getaddrinfo(TLS_HOST, TLS_PORT)})
        return {"ok": bool(addresses), "host": TLS_HOST, "addresses": addresses}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}


def probe_tls(trusted):
    try:
        context = (
            ssl.create_default_context(cafile=CA_FILE)
            if trusted
            else ssl.create_default_context()
        )
        connection = http.client.HTTPSConnection(
            TLS_HOST, TLS_PORT, timeout=3, context=context
        )
        try:
            connection.request("GET", "/")
            response = connection.getresponse()
            return {
                "ok": response.status == 200,
                "status": response.status,
                "body": response.read(65536).decode("utf-8"),
            }
        finally:
            connection.close()
    except ssl.SSLCertVerificationError as exc:
        return {
            "ok": False,
            "verify_code": exc.verify_code,
            "error": exc.verify_message,
        }
    except (OSError, ValueError, http.client.HTTPException) as exc:
        return {"ok": False, "error": str(exc)}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        try:
            url = urlsplit(self.path)
        except ValueError:
            self.send_json(400, {"error": "invalid request target"})
            return
        status = 200
        if url.path == "/health":
            result = {"status": "ok"}
        elif url.path == "/sum":
            try:
                params = parse_qs(url.query, strict_parsing=True)
                if set(params) != {"a", "b"} or any(
                    len(v) != 1 for v in params.values()
                ):
                    raise ValueError("expected one a and one b")
                result = {"result": int(params["a"][0]) + int(params["b"][0])}
            except (ValueError, KeyError):
                status, result = 400, {"error": "provide integer parameters a and b"}
        elif url.path == "/probe/dns":
            result = probe_dns()
        elif url.path == "/probe/tls-trusted":
            result = probe_tls(True)
        elif url.path == "/probe/tls-untrusted":
            result = probe_tls(False)
        else:
            status, result = 404, {"error": "not found"}
        self.send_json(status, result)

    def send_json(self, status, result):
        body = json.dumps(result).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def shutdown(signum, frame):
    threading.Thread(target=server.shutdown, daemon=True).start()


if __name__ == "__main__":
    server = ThreadingHTTPServer((HOST, PORT), Handler)
    signal.signal(signal.SIGTERM, shutdown)
    print(f"listening on {HOST}:{PORT}", flush=True)
    server.serve_forever(poll_interval=0.2)
    server.server_close()
