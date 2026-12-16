"""Проверить HTTP, DNS и HTTPS на уже загруженной базе."""

import http
import json
import subprocess
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.check_support import ToolError, require, run_app

CHECKS = ("health", "sum", "dns", "tls-trusted", "tls-untrusted")
FIXTURE_BASE = "redos8-current-base:provided"
FIXTURE_READY_TIMEOUT = 15
HTTP_PROBE = """
import http.client
import json
import sys

client = http.client.HTTPConnection("127.0.0.1", 8080, timeout=float(sys.argv[2]))
try:
    client.request("GET", sys.argv[1])
    reply = client.getresponse()
    print(json.dumps({"status": reply.status, "body": reply.read(65536).decode(errors="replace")}))
except (OSError, http.client.HTTPException) as exc:
    print(json.dumps({"status": None, "error": str(exc)}))
finally:
    client.close()
"""
TCP_PROBE = """
import socket
import sys

try:
    with socket.create_connection(("127.0.0.1", 8443), timeout=0.5):
        pass
except OSError:
    sys.exit(3)
"""


def get(run, api, path, timeout):
    result = run.docker(
        "exec", api, "python3", "-c", HTTP_PROBE, path, str(timeout), timeout=timeout
    )
    if result.returncode:
        state = require(
            run.docker("container", "inspect", "--format", "{{.State.Status}}", api)
        )
        if state == "exited":
            return {"status": None, "error": "API container exited; see Docker logs"}
    reply = json.loads(require(result))
    if reply["status"] is not None:
        try:
            reply["body"] = json.loads(reply["body"])
        except ValueError:
            pass
    return reply


def wait_ready(timeout, probe):
    deadline = time.monotonic() + timeout
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            if probe(remaining):
                return True
        except subprocess.TimeoutExpired:
            return False
        time.sleep(min(0.15, max(0, deadline - time.monotonic())))
    return False


def check_http(run, api, name, path, expected):
    run.begin()
    try:
        reply = get(run, api, path, run.args.test_timeout)
    except subprocess.TimeoutExpired:
        run.record(name, "FAIL", expected, reason="HTTP check timed out")
        return
    body = reply.get("body")
    passed = reply["status"] == http.HTTPStatus.OK and body == expected
    if name == "tls-untrusted" and reply["status"] == http.HTTPStatus.OK and isinstance(body, dict):
        passed = body.get("ok") is False and body.get("verify_code") in expected["verify_code"]
    run.check(name, expected, reply, passed)


def run_network_checks(run, api, fixture_addresses):
    expected_checks = [
        (
            "dns",
            "/probe/dns",
            {"ok": True, "host": "tls-server", "addresses": fixture_addresses},
        ),
        (
            "tls-trusted",
            "/probe/tls-trusted",
            {"ok": True, "status": 200, "body": "practice tls ok"},
        ),
        (
            "tls-untrusted",
            "/probe/tls-untrusted",
            {"ok": False, "verify_code": [20, 21]},
        ),
    ]
    for name, path, expected in expected_checks:
        check_http(run, api, name, path, expected)


def verify_network(run, api, network):
    run.begin()
    fixture_image = f"practice2-tls-fixture:{run.id}"
    if run.inspect_image(FIXTURE_BASE) is None:
        raise ToolError(f"Local TLS fixture base {FIXTURE_BASE} is missing")
    if not run.build(
        fixture_image,
        "apps/api",
        "--target",
        "tls-fixture",
        name="tls-fixture-build",
        failure_status="ERROR",
    ):
        return

    tls = f"practice2-tls-{run.id}"
    run.create(
        "container",
        tls,
        "--network",
        network,
        "--network-alias",
        "tls-server",
        fixture_image,
    )
    try:
        if error := run.start(tls):
            raise ToolError(error)

        def fixture_ready(remaining):
            result = run.docker(
                "exec", tls, "python3", "-c", TCP_PROBE, timeout=remaining
            )
            return result.returncode != 3 and require(result) == ""

        if not wait_ready(FIXTURE_READY_TIMEOUT, fixture_ready):
            raise ToolError("Local HTTPS fixture did not become ready")
        networks = json.loads(require(
            run.docker(
                "container",
                "inspect",
                "--format",
                "{{json .NetworkSettings.Networks}}",
                tls,
            )
        ))
        fixture_addresses = sorted(
            networks[network][key] for key in ("IPAddress", "GlobalIPv6Address")
            if networks[network].get(key)
        )
        if not fixture_addresses:
            raise ToolError("Local HTTPS fixture has no address in the test network")
        run_network_checks(run, api, fixture_addresses)
    finally:
        run.capture_logs(tls)


def verify(run):
    if run.args.prepared_image:
        run.image = run.args.prepared_image
    elif not run.build_app(run.image, "apps/api"):
        return
    run.final_image = run.inspect_image(run.image)
    if run.final_image is None:
        raise ToolError(f"Local app image {run.image} is missing")

    network, api = (f"practice2-{kind}-{run.id}" for kind in ("net", "api"))
    run.begin()
    run.create("network", network, "--internal")
    run.create("container", api, "--network", network, run.image)
    expected = {"status": 200, "body": {"status": "ok"}}
    actual = None

    def api_ready(remaining):
        nonlocal actual
        actual = get(run, api, "/health", min(5, remaining))
        return actual == expected

    try:
        if error := run.start(api):
            run.record("health", "FAIL", expected, reason=error)
            return
        ready = wait_ready(run.args.ready_timeout, api_ready)
        run.check("health", expected, actual, ready, "API readiness timed out")
        if not ready:
            return
        check_http(run, api, "sum", "/sum?a=2&b=3", {"result": 5})
        verify_network(run, api, network)
    finally:
        run.capture_logs(api)


if __name__ == "__main__":
    sys.exit(run_app("api", CHECKS, verify))
