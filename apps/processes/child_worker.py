"""Учебный дочерний процесс, который принимает SIGTERM."""

import os
import signal
import time


def main():
    stopping = False

    def handle_term(signum, frame):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, handle_term)
    print(f"worker_ready pid={os.getpid()}", flush=True)
    while not stopping:
        time.sleep(0.05)
    print(f"worker_stopped pid={os.getpid()} signal=SIGTERM", flush=True)


if __name__ == "__main__":
    main()
