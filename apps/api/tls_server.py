"""Локальный учебный HTTPS-сервер; сертификаты только для теста."""

import ssl
from http.server import BaseHTTPRequestHandler, HTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b"practice tls ok"
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


server = HTTPServer(("0.0.0.0", 8443), Handler)
context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
context.load_cert_chain("/app/certs/server.pem", "/app/certs/server-key.pem")
server.socket = context.wrap_socket(server.socket, server_side=True)
server.serve_forever()
