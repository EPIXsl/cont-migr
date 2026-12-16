"""Проверить остановку рабочего процесса и обработку учебного аудио."""

import json
import re
import subprocess
import sys
import time
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.check_support import ToolError, require, run_app

CHECKS = ("sigterm", "ffmpeg-missing", "ffmpeg-audio", "ffmpeg-speech-audio")
MISSING = {"exit_code": 127, "stderr": "ffmpeg not found on PATH"}
AUDIO = {
    "exit_code": 0,
    "audio_bytes": 1600,
    "sha256": "a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f",
}
SPEECH_AUDIO = {
    "exit_code": 0,
    "sample_rate_hz": 16000,
    "channels": 1,
    "sample_width_bytes": 2,
    "frames": 4000,
    "fragment_durations_ms": [100.0, 150.0],
    "duration_ms": 250.0,
    "fragment_order_ok": True,
}


def wait_code(run, container, timeout):
    return int(require(run.docker("wait", container, timeout=timeout)))


def logs(run, container, timeout=30):
    result = run.docker("logs", container, timeout=timeout)
    require(result)
    return result.stdout.strip(), result.stderr.strip()


def wait_ready(run, container):
    deadline = time.monotonic() + run.args.ready_timeout
    while (remaining := deadline - time.monotonic()) > 0:
        stdout, _ = logs(run, container, timeout=remaining)
        parent = re.search(
            r"^parent_ready pid=1 worker_pid=(\d+)$", stdout, re.MULTILINE
        )
        if parent and f"worker_ready pid={parent[1]}" in stdout.splitlines():
            return parent[1]
        time.sleep(min(0.1, max(0, deadline - time.monotonic())))
    return None


def check_sigterm(run):
    run.begin()
    name = "sigterm"
    expected = {
        "exit_code": 0,
        "parent_pid": 1,
        "worker_stopped_by": "SIGTERM",
        "worker_exit_code": 0,
    }
    container = f"practice2-processes-sigterm-{run.id}"
    run.create("container", container, "--network", "none", run.image)
    if error := run.start(container):
        run.record(name, "FAIL", expected, reason=error)
        run.capture_logs(container)
        return
    phase = "readiness"
    try:
        worker_pid = wait_ready(run, container)
        if worker_pid is None:
            run.record(
                name,
                "FAIL",
                expected,
                reason="Parent or worker did not become ready in time",
            )
            run.capture_logs(container)
            return
        phase = "shutdown"
        deadline = time.monotonic() + run.args.test_timeout
        require(
            run.docker(
                "kill", "--signal", "SIGTERM", container, timeout=run.args.test_timeout
            )
        )
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise subprocess.TimeoutExpired("docker wait", run.args.test_timeout)
        code = wait_code(run, container, remaining)
    except subprocess.TimeoutExpired:
        run.record(name, "FAIL", expected, reason=f"Container {phase} timed out")
        run.capture_logs(container)
        return

    stdout, stderr = logs(run, container)
    events = stdout.splitlines()
    expected_events = [
        f"parent_term signal=SIGTERM worker_pid={worker_pid}",
        f"worker_stopped pid={worker_pid} signal=SIGTERM",
        f"parent_reaped worker_pid={worker_pid} exit_code=0",
    ]
    # Все три события должны относиться к тому же PID и идти после готовности.
    actual_events = [event for event in events if event in expected_events]
    ready_events = {f"parent_ready pid=1 worker_pid={worker_pid}", f"worker_ready pid={worker_pid}"}
    ready_before_shutdown = (
        expected_events[0] in events
        and ready_events.issubset(events[:events.index(expected_events[0])])
    )
    run.check(
        name,
        expected,
        {
            "exit_code": code,
            "worker_pid": int(worker_pid),
            "stdout": stdout,
            "stderr": stderr,
        },
        code == 0 and not stderr and ready_before_shutdown and actual_events == expected_events,
    )


def run_audio(run, image, name, expected, mode, *options):
    run.begin()
    container = f"practice2-{name}-{run.id}"
    run.create("container", container, "--network", "none", *options, image, mode)
    if error := run.start(container):
        run.record(name, "FAIL", expected, reason=error)
        run.capture_logs(container)
        return None
    try:
        code = wait_code(run, container, run.args.test_timeout)
    except subprocess.TimeoutExpired:
        run.record(
            name, "FAIL", expected, reason="Audio processing did not finish in time"
        )
        run.capture_logs(container)
        return None
    stdout, stderr = logs(run, container)
    return {"exit_code": code, "stdout": stdout, "stderr": stderr}


def check_audio(run, image, missing):
    name, expected = ("ffmpeg-missing", MISSING) if missing else ("ffmpeg-audio", AUDIO)
    actual = run_audio(run, image, name, expected, "audio")
    if actual is None:
        return
    stdout, stderr = actual["stdout"], actual["stderr"]
    if missing:
        passed = (
            actual["exit_code"] == expected["exit_code"]
            and stderr == expected["stderr"]
            and not stdout
        )
    else:
        match = re.fullmatch(r"audio_bytes=(\d+) sha256=([0-9a-f]{64})", stdout)
        actual["audio_bytes"] = int(match[1]) if match else None
        actual["sha256"] = match[2] if match else None
        passed = not stderr and all(
            actual[key] == value for key, value in expected.items()
        )
    run.check(name, expected, actual, passed)


def check_speech_audio(run, image):
    name = "ffmpeg-speech-audio"
    actual = run_audio(
        run,
        image,
        name,
        SPEECH_AUDIO,
        "speech-audio",
        "--tmpfs",
        "/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777",
    )
    if actual is None:
        return
    try:
        measured = json.loads(actual["stdout"])
    except json.JSONDecodeError:
        measured = None
    if isinstance(measured, dict):
        actual.update(
            {key: measured.get(key) for key in SPEECH_AUDIO if key != "exit_code"}
        )
    passed = (
        not actual["stderr"]
        and actual.get("fragment_order_ok") is True
        and all(actual.get(key) == value for key, value in SPEECH_AUDIO.items())
    )
    run.check(name, SPEECH_AUDIO, actual, passed)


def verify(run):
    if run.args.prepared_image:
        run.image = run.args.prepared_image
    elif not run.build_app(run.image, "apps/processes", target="processes"):
        return
    run.final_image = run.inspect_image(run.image)
    if run.final_image is None:
        raise ToolError(f"Local app image {run.image} is missing")
    check_sigterm(run)
    check_audio(run, run.image, missing=True)

    audio_image = run.args.prepared_audio_image or f"practice2-processes-audio:{run.id}"
    if not run.args.prepared_audio_image:
        if not run.build_app(
            audio_image, "apps/processes", target="audio", name="audio-build"
        ):
            return
    run.variant_images["audio"] = run.inspect_image(audio_image)
    if run.variant_images["audio"] is None:
        raise ToolError(f"Local audio image {audio_image} is missing")
    check_audio(run, audio_image, missing=False)
    check_speech_audio(run, audio_image)


def configure(parser):
    parser.add_argument(
        "--prepared-audio-image",
        help="Run audio check against a locally built audio image",
    )


if __name__ == "__main__":
    sys.exit(run_app("processes", CHECKS, verify, configure=configure))
