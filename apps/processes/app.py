"""Дочерний процесс и учебная обработка аудио внешней утилитой."""

import argparse
import hashlib
import io
import json
import os
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

MISSING_FFMPEG = "ffmpeg not found on PATH"


def serve():
    stopping = False

    def handle_term(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, handle_term)
    script = Path(__file__).with_name("child_worker.py")
    worker = subprocess.Popen([sys.executable, "-u", str(script)])
    print(f"parent_ready pid={os.getpid()} worker_pid={worker.pid}", flush=True)
    while not stopping:
        if worker.poll() is not None:
            print(
                f"worker exited before SIGTERM (code={worker.returncode})",
                file=sys.stderr,
            )
            return 1
        time.sleep(0.05)

    print(f"parent_term signal=SIGTERM worker_pid={worker.pid}", flush=True)
    worker.terminate()
    try:
        code = worker.wait(timeout=5)
    except subprocess.TimeoutExpired:
        worker.kill()
        worker.wait()
        print("worker did not stop in 5 seconds and was killed", file=sys.stderr)
        return 1
    print(f"parent_reaped worker_pid={worker.pid} exit_code={code}", flush=True)
    return 0 if code == 0 else 1


def wav_bytes(samples, sample_rate):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as stream:
        stream.setparams((1, 2, sample_rate, 0, "NONE", "not compressed"))
        stream.writeframes(struct.pack(f"<{len(samples)}h", *samples))
    return buffer.getvalue()


def process_audio():
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        print(MISSING_FFMPEG, file=sys.stderr)
        return 127

    command = [
        ffmpeg,
        "-hide_banner",
        "-nostdin",
        "-loglevel",
        "error",
        "-f",
        "wav",
        "-i",
        "pipe:0",
        "-af",
        "volume=0.5",
        "-c:a",
        "pcm_s16le",
        "-f",
        "s16le",
        "pipe:1",
    ]
    try:
        result = subprocess.run(
            command,
            input=wav_bytes((-12000, -6000, 0, 6000, 12000) * 160, 8000),
            capture_output=True,
            timeout=10,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"could not process audio with ffmpeg: {exc}", file=sys.stderr)
        return 1
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip()
        print(f"ffmpeg failed (code={result.returncode}): {detail}", file=sys.stderr)
        return 1
    digest = hashlib.sha256(result.stdout).hexdigest()
    print(f"audio_bytes={len(result.stdout)} sha256={digest}")
    return 0


def audio_duration_ms(ffprobe, path):
    result = subprocess.run(
        [
            ffprobe, "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        capture_output=True,
        check=True,
        timeout=5,
    )
    return float(result.stdout.strip()) * 1000


def prepare_speech_audio():
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg is None:
        print(MISSING_FFMPEG, file=sys.stderr)
        return 127
    ffprobe = shutil.which("ffprobe")
    if ffprobe is None:
        print("ffprobe not found on PATH", file=sys.stderr)
        return 127

    command = [ffmpeg, "-hide_banner", "-nostdin", "-loglevel", "error"]
    filters = (
        "[0:a]aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono[first];"
        "[1:a]aformat=sample_fmts=s16:sample_rates=16000:channel_layouts=mono[second];"
        "[first][second]concat=n=2:v=0:a=1[merged]"
    )
    try:
        with tempfile.TemporaryDirectory() as directory:
            wav_input = Path(directory) / "first.wav"
            flac_input = Path(directory) / "second.flac"
            merged = Path(directory) / "merged.wav"
            # Разный знак отсчётов позволяет проверить порядок фрагментов после склейки.
            wav_input.write_bytes(wav_bytes((4000,) * 800, 8000))
            subprocess.run(
                [*command, "-f", "wav", "-i", "pipe:0", "-c:a", "flac", str(flac_input)],
                input=wav_bytes((-6000,) * 1800, 12000),
                capture_output=True,
                check=True,
                timeout=10,
            )
            subprocess.run(
                [
                    *command,
                    "-i", str(wav_input),
                    "-i", str(flac_input),
                    "-filter_complex", filters,
                    "-map", "[merged]",
                    "-c:a", "pcm_s16le",
                    str(merged),
                ],
                capture_output=True,
                check=True,
                timeout=10,
            )
            with wave.open(str(merged), "rb") as stream:
                rate = stream.getframerate()
                channels = stream.getnchannels()
                width = stream.getsampwidth()
                frames = stream.getnframes()
                pcm = stream.readframes(frames)
            fragment_durations = [audio_duration_ms(ffprobe, path) for path in (wav_input, flac_input)]
            duration = audio_duration_ms(ffprobe, merged)
        if (channels, width) != (1, 2) or not frames or len(pcm) != frames * width:
            print("unexpected PCM data in the merged WAV", file=sys.stderr)
            return 1
        first = struct.unpack_from("<h", pcm, (frames // 5) * width)[0]
        second = struct.unpack_from("<h", pcm, (frames * 4 // 5) * width)[0]
    except subprocess.CalledProcessError as exc:
        detail = exc.stderr.decode(errors="replace").strip()
        tool = Path(exc.cmd[0]).name
        print(f"{tool} failed (code={exc.returncode}): {detail}", file=sys.stderr)
        return 1
    except (OSError, EOFError, ValueError, wave.Error, subprocess.TimeoutExpired) as exc:
        print(f"could not prepare speech audio: {exc}", file=sys.stderr)
        return 1

    result = {
        "sample_rate_hz": rate,
        "channels": channels,
        "sample_width_bytes": width,
        "frames": frames,
        "fragment_durations_ms": fragment_durations,
        "duration_ms": duration,
        "fragment_order_ok": first > 1000 and second < -1000,
    }
    print(json.dumps(result))
    return 0


def main():
    parser = argparse.ArgumentParser()
    modes = {"serve": serve, "audio": process_audio, "speech-audio": prepare_speech_audio}
    parser.add_argument("mode", choices=modes, default="serve", nargs="?")
    return modes[parser.parse_args().mode]()


if __name__ == "__main__":
    sys.exit(main())
