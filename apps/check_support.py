"""Логи, результаты и локальные ресурсы для проверок учебных приложений."""

import argparse
import json
import math
import platform
import re
import subprocess
import sys
import time
import uuid
from pathlib import Path
from threading import TIMEOUT_MAX

ROOT = Path(__file__).resolve().parents[1]
LABEL = "org.practice2.run"
IMAGE_FIELDS = (
    '{"id":{{json .Id}},"size_bytes":{{json .Size}},'
    '"os":{{json .Os}},"architecture":{{json .Architecture}},'
    '"repo_digests":{{json (index . "RepoDigests")}}}'
)
DOCKER_ID = re.compile(r"[0-9a-f]{64}")


class ToolError(RuntimeError):
    pass


def positive_seconds(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError, OverflowError):
        seconds = math.nan
    if not 0 < seconds <= TIMEOUT_MAX:
        raise argparse.ArgumentTypeError(f"expected seconds greater than 0 and at most {TIMEOUT_MAX:g}")
    return seconds


def absent(result, resource):
    return bool(result.returncode) and f"no such {resource}" in result.stderr.lower()


def require(result):
    if result.returncode:
        raise ToolError(
            result.stderr.strip() or f"Docker exited with {result.returncode}"
        )
    return result.stdout.strip()


class Run:
    def __init__(
        self, app, args, *, log_dir=None, report_root=None, build_spec=None, quiet=False
    ):
        self.id = uuid.uuid4().hex[:12]
        self.app = app
        self.args = args
        self.output = args.output or ROOT / "results" / f"{app}-{self.id}"
        self.logs = log_dir or self.output / "logs"
        self.logs.mkdir(parents=True, exist_ok=False)
        self.report_root = report_root or self.output
        self.build_spec = build_spec
        self.quiet = quiet
        self.checks = []
        self.resources = []
        self.base = None
        self.final_image = None
        self.variant_images = {}
        self.engine = None
        self.command_number = 0
        self.commands = []
        self.builds = []
        self.image = f"practice2-{app}:{self.id}"
        self.begin()

    def begin(self):
        self.check_started = time.monotonic()
        self.check_command_start = len(self.commands)

    def docker(self, *args, timeout=30):
        command = ["docker", *args]
        self.command_number += 1
        filename = f"{self.command_number:03d}-{args[0]}.log"
        started = time.monotonic()
        stdout, stderr, outcome = "", "", "command could not start"
        returncode = None
        try:
            result = subprocess.run(
                command, cwd=ROOT, capture_output=True, timeout=timeout
            )
            stdout = result.stdout.decode("utf-8", errors="replace")
            stderr = result.stderr.decode("utf-8", errors="replace")
            returncode = result.returncode
            outcome = f"exit code {result.returncode}"
            return subprocess.CompletedProcess(
                command, result.returncode, stdout, stderr
            )
        except subprocess.TimeoutExpired as exc:
            stdout = (exc.stdout or b"").decode("utf-8", errors="replace")
            stderr = (exc.stderr or b"").decode("utf-8", errors="replace")
            outcome = f"timeout after {timeout:g}s"
            raise
        except OSError as exc:
            stderr = str(exc)
            raise
        finally:
            duration = time.monotonic() - started
            log_file = self.logs / filename
            log_file.write_text(
                f"{json.dumps(command)}\n{outcome}; {duration:.3f}s\n"
                f"--- stdout ---\n{stdout}\n--- stderr ---\n{stderr}\n",
                encoding="utf-8",
            )
            self.commands.append(
                dict(
                    command=command,
                    return_code=returncode,
                    outcome=outcome,
                    duration_seconds=round(duration, 3),
                    log_path=log_file.relative_to(self.report_root).as_posix(),
                )
            )

    def record(
        self, name, status, expected=None, actual=None, reason=None, log_path=None
    ):
        logs = self.commands[self.check_command_start :]
        self.checks.append(
            dict(
                check=name,
                status=status,
                expected=expected,
                actual=actual,
                reason=reason,
                duration_seconds=round(time.monotonic() - self.check_started, 3),
                log_path=log_path or (logs[-1]["log_path"] if logs else None),
            )
        )
        self.begin()
        if self.quiet:
            return
        details = (
            f" {json.dumps(actual, ensure_ascii=False)}" if actual is not None else ""
        )
        print(f"{status} {name}{details}{' — ' + reason if reason else ''}", flush=True)

    def check(
        self,
        name,
        expected,
        actual,
        passed,
        reason="Actual result differs from expected",
    ):
        self.record(
            name,
            "PASS" if passed else "FAIL",
            expected,
            actual,
            None if passed else reason,
        )

    def skip_remaining(self, checks):
        recorded = {item["check"] for item in self.checks}
        failure = next((item for item in reversed(self.checks) if item["status"] != "PASS"), None)
        reason = "A prerequisite was not completed"
        log_path = None
        if failure is not None:
            reason = f"Prerequisite did not pass ({failure['check']}): {failure['reason']}"
            log_path = failure["log_path"]
        for name in checks:
            if name not in recorded:
                self.record(name, "SKIP", reason=reason, log_path=log_path)

    def inspect_image(self, image):
        result = self.docker("image", "inspect", "--format", IMAGE_FIELDS, image)
        if absent(result, "image"):
            return None
        return json.loads(require(result))

    def build_app(self, image, context, *, target=None, name="build"):
        options = ["--build-arg", f"BASE_IMAGE={self.args.base}"]
        if self.build_spec:
            context, dockerfile, candidate_target = self.build_spec
            options += ["-f", str(dockerfile)]
            target = target or candidate_target
        if target:
            options += ["--target", target]
        return self.build(image, str(context), *options, name=name)

    def build(self, image, context, *extra, name="build", failure_status="FAIL"):
        self.begin()
        try:
            result = self.docker(
                "build",
                "--progress=plain",
                "-t",
                image,
                *extra,
                context,
                timeout=self.args.build_timeout,
            )
        except subprocess.TimeoutExpired:
            self.builds.append(
                dict(self.commands[-1], check=name, image=image, status=failure_status)
            )
            self.record(name, failure_status, reason="Build timed out")
            return False
        except OSError as exc:
            build = self.commands[-1]
            self.builds.append(dict(build, check=name, image=image, status="ERROR"))
            self.record(name, "ERROR", reason=str(exc), log_path=build["log_path"])
            return False
        build = self.commands[-1]
        if result.returncode:
            try:
                require(self.docker("version", "--format", "{{.Server.Version}}"))
            except (ToolError, OSError, subprocess.TimeoutExpired) as exc:
                self.builds.append(dict(build, check=name, image=image, status="ERROR"))
                self.record(
                    name,
                    "ERROR",
                    actual={"exit_code": result.returncode},
                    reason=f"Docker did not respond after build failure: {exc}",
                    log_path=build["log_path"],
                )
                return False
            self.builds.append(
                dict(build, check=name, image=image, status=failure_status)
            )
            self.record(
                name,
                failure_status,
                actual={"exit_code": result.returncode},
                reason="Image build failed; see Docker build log",
                log_path=build["log_path"],
            )
            return False
        self.builds.append(dict(build, check=name, image=image, status="PASS"))
        return True

    def create(self, resource, name, *options):
        self.resources.append((resource, name))
        label = f"{LABEL}={self.id}"
        if resource == "network":
            require(self.docker("network", "create", "--label", label, *options, name))
        else:
            require(
                self.docker(
                    "create",
                    "--pull=never",
                    "--label",
                    label,
                    "--name",
                    name,
                    "--read-only",
                    "--user",
                    "10001",
                    *options,
                )
            )

    def start(self, name):
        result = self.docker("start", name)
        if not result.returncode:
            return None
        state = json.loads(
            require(
                self.docker("container", "inspect", "--format", "{{json .State}}", name)
            )
        )
        if state["Error"]:
            return state["Error"]
        require(result)

    def capture_logs(self, *names):
        for name in names:
            try:
                require(self.docker("logs", name))
            except (ToolError, OSError, subprocess.TimeoutExpired) as exc:
                self.record("container-logs", "ERROR", reason=str(exc))

    def cleanup(self):
        for resource, name in reversed(self.resources):
            try:
                self.begin()
                labels = ".Config.Labels" if resource == "container" else ".Labels"
                label = f'{{{{index {labels} "{LABEL}"}}}}'
                result = self.docker(resource, "inspect", "--format", "{{.Id}} " + label, name)
                if absent(result, resource) or absent(result, "object"):
                    continue
                resource_id, _, owner = require(result).partition(" ")
                if owner != self.id or not DOCKER_ID.fullmatch(resource_id):
                    raise ToolError(f"Cannot confirm ownership of {resource} {name}")
                flags = ["--force"] if resource == "container" else []
                removed = self.docker(resource, "rm", *flags, resource_id)
                if not absent(removed, resource) and not absent(removed, "object"):
                    require(removed)
            except (ToolError, OSError, subprocess.TimeoutExpired) as exc:
                self.record("cleanup", "ERROR", reason=str(exc))

    def report(self):
        counts = {
            status: sum(x["status"] == status for x in self.checks)
            for status in ("PASS", "FAIL", "SKIP", "ERROR")
        }
        exit_code = (
            2 if counts["ERROR"] or counts["SKIP"] else int(bool(counts["FAIL"]))
        )
        payload = dict(
            run_id=self.id,
            app=self.app,
            docker_engine=self.engine,
            host=platform.platform(),
            requested_base=self.args.base,
            base=self.base,
            image=self.final_image,
            counts=counts,
            exit_code=exit_code,
            checks=self.checks,
            logs="logs/",
        )
        if self.variant_images:
            payload["variant_images"] = self.variant_images
        (self.output / "report.json").write_text(
            json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )
        print(f"Report: {self.output / 'report.json'}", flush=True)
        return exit_code


def run_app(app, checks, verify, configure=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="redos8-current-base:provided")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--build-timeout", type=positive_seconds, default=600)
    parser.add_argument("--ready-timeout", type=positive_seconds, default=30)
    parser.add_argument("--test-timeout", type=positive_seconds, default=30)
    parser.add_argument(
        "--prepared-image", help="Run the same checks against a locally built app image"
    )
    if configure is not None:
        configure(parser)
    args = parser.parse_args()
    try:
        if args.output is not None:
            args.output.mkdir(parents=True, exist_ok=False)
        run = Run(app, args)
        try:
            run.engine = require(
                run.docker(
                    "version",
                    "--format",
                    "{{.Server.Version}} {{.Server.Os}}/{{.Server.Arch}}",
                )
            )
            run.base = run.inspect_image(args.base)
            if run.base is None:
                run.record(
                    "availability",
                    "SKIP",
                    reason=f"Base image {args.base} is not available locally",
                )
            else:
                verify(run)
        except Exception as exc:
            run.record("tool", "ERROR", reason=f"{type(exc).__name__}: {exc}")
        finally:
            run.skip_remaining(checks)
            run.cleanup()
        return run.report()
    except OSError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
