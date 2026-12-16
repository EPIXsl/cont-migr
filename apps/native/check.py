"""Собрать приложение B и проверить результат вычисления."""

import re
import subprocess
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from apps.check_support import ToolError, require, run_app

EXPECTED_CHECKSUM = 268435456


def verify(run):
    if run.args.prepared_image:
        run.image = run.args.prepared_image
    elif not run.build_app(run.image, "apps/native"):
        return
    run.final_image = run.inspect_image(run.image)
    if run.final_image is None:
        raise ToolError(f"Local app image {run.image} is missing")
    container = f"practice2-native-{run.id}"
    run.begin()
    run.create("container", container, "--network", "none", run.image)
    try:
        if error := run.start(container):
            run.record("calculation", "FAIL", EXPECTED_CHECKSUM, reason=error)
            return
        code = int(
            require(run.docker("wait", container, timeout=run.args.test_timeout))
        )
        result = run.docker("logs", container)
        stdout = require(result)
        stderr = result.stderr.strip()
        output = re.fullmatch(r"n=512 threads=2 checksum=(\d+)", stdout)
        checksum = int(output[1]) if output else None
        run.check(
            "calculation",
            EXPECTED_CHECKSUM,
            {"exit_code": code, "checksum": checksum, "stdout": stdout, "stderr": stderr},
            code == 0 and checksum == EXPECTED_CHECKSUM and not stderr,
        )
    except subprocess.TimeoutExpired as exc:
        if exc.cmd[1] != "wait":
            raise
        run.record(
            "calculation", "FAIL", EXPECTED_CHECKSUM, reason="Calculation timed out"
        )
        run.capture_logs(container)


if __name__ == "__main__":
    sys.exit(run_app("native", ("calculation",), verify))
