"""Запускает проверку команды внутри образа её приложения."""

import subprocess

from apps.check_support import ToolError, require

CHECKS = ("product-check",)


def verify(run):
    if not run.build_app(run.image, run.build_spec[0]):
        return
    run.final_image = run.inspect_image(run.image)
    if not run.final_image:
        raise ToolError(f"Local app image {run.image} is missing")

    command = run.args.check_command
    name = f"practice2-check-{run.id}"
    expected = {"exit_code": 0}
    run.begin()
    run.create(
        "container", name, "--network", "none", "--tmpfs", "/tmp",
        "--entrypoint", command[0], run.image, *command[1:],
    )
    if error := run.start(name):
        run.record("product-check", "ERROR", expected, reason=error)
        return
    try:
        result = run.docker("wait", name, timeout=run.args.test_timeout)
    except subprocess.TimeoutExpired:
        run.capture_logs(name)
        run.record("product-check", "FAIL", expected, reason="Product check timed out")
        return
    code = int(require(result))
    logs = run.docker("logs", name)
    require(logs)
    actual = {
        "exit_code": code,
        "stdout_tail": logs.stdout.strip()[-2000:],
        "stderr_tail": logs.stderr.strip()[-2000:],
    }
    if code in (0, 1):
        run.check("product-check", expected, actual, code == 0, "Product check reported a mismatch")
    else:
        run.record("product-check", "ERROR", expected, actual, "Product check could not complete")
