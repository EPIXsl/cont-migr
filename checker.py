"""Собирает приложения и запускает выбранные проверки на локальных базах Docker."""

import argparse
import json
import platform
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

from apps import custom
from apps.api import check as api
from apps.check_support import ROOT, Run, positive_seconds, require
from apps.native import check as native
from apps.processes import check as processes

PROFILES = {
    "api": (api.verify, api.CHECKS),
    "native": (native.verify, ("calculation",)),
    "processes": (processes.verify, processes.CHECKS),
    "custom": (custom.verify, custom.CHECKS),
}
STATUSES = ("PASS", "FAIL", "SKIP", "ERROR")
ID = re.compile(r"[a-z][a-z0-9_-]{0,40}")
IMAGE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9./_:@-]{0,254}")


class ConfigError(ValueError):
    pass


def fail(field, problem):
    raise ConfigError(f"{field}: {problem}")


def object_fields(data, field, required, optional=()):
    if not isinstance(data, dict):
        fail(field, "expected an object")
    for key in required:
        if key not in data:
            fail(f"{field}.{key}", "required")
    for key in data:
        if key not in required and key not in optional:
            fail(f"{field}.{key}", "unknown field")


def unique_keys(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            fail(key, "duplicate JSON key")
        data[key] = value
    return data


def project_path(value, field, parent, *, directory=False):
    if not isinstance(value, str) or not value.strip() or Path(value).is_absolute():
        fail(field, "expected a relative project path")
    try:
        path = (parent / value).resolve()
        exists = path.is_dir() if directory else path.is_file()
    except (OSError, RuntimeError, ValueError):
        fail(field, "invalid path")
    if not path.is_relative_to(ROOT) or not exists:
        fail(field, "path must exist inside the project")
    return path


def read_config(path):
    data = json.loads(
        path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys
    )
    object_fields(data, "config", ("runtime", "timeouts", "environments", "apps"))
    if data["runtime"] != "docker":
        fail("runtime", "expected docker")
    timeouts = data["timeouts"]
    object_fields(timeouts, "timeouts", ("build", "ready", "test"))
    for key, value in timeouts.items():
        if type(value) not in (int, float):
            fail(f"timeouts.{key}", "expected a number")
        try:
            timeouts[key] = positive_seconds(value)
        except argparse.ArgumentTypeError as exc:
            fail(f"timeouts.{key}", str(exc))

    for group in ("environments", "apps"):
        if not isinstance(data[group], list) or not data[group]:
            fail(group, "expected a nonempty array")
        names = set()
        for index, item in enumerate(data[group]):
            field = f"{group}[{index}]"
            if group == "environments":
                object_fields(
                    item, field, ("id", "base_image", "required"), ("dockerfile",)
                )
                if not isinstance(item["base_image"], str) or not IMAGE.fullmatch(
                    item["base_image"]
                ):
                    fail(f"{field}.base_image", "expected a Docker image reference")
                if type(item["required"]) is not bool:
                    fail(f"{field}.required", "expected true or false")
                if "dockerfile" in item:
                    item["dockerfile"] = project_path(
                        item["dockerfile"], f"{field}.dockerfile", ROOT
                    )
            else:
                object_fields(item, field, ("id", "context", "dockerfile", "profile"), ("check_command",))
                if (
                    not isinstance(item["profile"], str)
                    or item["profile"] not in PROFILES
                ):
                    fail(f"{field}.profile", "expected api, native, processes or custom")
                if item["profile"] == "custom":
                    command = item.get("check_command")
                    if (not isinstance(command, list) or not command
                            or not all(isinstance(arg, str) and "\x00" not in arg for arg in command)
                            or not command[0].strip()):
                        fail(f"{field}.check_command", "expected a program and its arguments as a JSON array")
                elif "check_command" in item:
                    fail(f"{field}.check_command", "only supported for the custom profile")
                item["context"] = project_path(
                    item["context"], f"{field}.context", ROOT, directory=True
                )
                item["dockerfile"] = project_path(
                    item["dockerfile"], f"{field}.dockerfile", item["context"]
                )
            name = item["id"]
            if not isinstance(name, str) or not ID.fullmatch(name):
                fail(
                    f"{field}.id",
                    "expected lowercase letters, digits, hyphens or underscores",
                )
            if name in names:
                fail(f"{field}.id", f"duplicate id {name}")
            names.add(name)
    if not any(env["required"] for env in data["environments"]):
        fail("environments", "expected at least one required environment")
    return data


def args_for(output, timeouts, base=None):
    return SimpleNamespace(
        output=output,
        base=base,
        build_timeout=timeouts["build"],
        ready_timeout=timeouts["ready"],
        test_timeout=timeouts["test"],
        prepared_image=None,
        prepared_audio_image=None,
    )


def row(item, env=None, app=None):
    return dict(
        environment_id=env["id"] if env else None,
        app_id=app["id"] if app else None,
        check_id=item["check"],
        required=env["required"] if env else True,
        **{
            key: item[key]
            for key in (
                "status",
                "expected",
                "actual",
                "duration_seconds",
                "reason",
                "log_path",
            )
        },
    )


def skipped(profile, reason, log_path):
    return [
        dict(
            check=name,
            status="SKIP",
            expected=None,
            actual=None,
            duration_seconds=0.0,
            reason=reason,
            log_path=log_path,
        )
        for name in PROFILES[profile][1]
    ]


def execute_app(output, config, env, app, base):
    profile = app["profile"]
    verify, checks = PROFILES[profile]
    target_file = env.get("dockerfile")
    specification = (app["context"], app["dockerfile"], None)
    if target_file:
        if profile == "custom":
            specification = (app["context"], target_file, None)
        else:
            specification = (ROOT, target_file, profile)
    args = args_for(output, config["timeouts"], env["base_image"])
    if profile == "custom":
        args.check_command = app["check_command"]
    run = Run(
        app["id"],
        args,
        log_dir=output / "logs" / env["id"] / app["id"],
        report_root=output,
        build_spec=specification,
        quiet=True,
    )
    run.base = base
    try:
        verify(run)
    except Exception as exc:
        run.record("tool", "ERROR", reason=f"{type(exc).__name__}: {exc}")
    finally:
        run.skip_remaining(checks)
        run.cleanup()
    results = [row(item, env, app) for item in run.checks]
    metadata = dict(
        id=app["id"],
        profile=profile,
        run_id=run.id,
        image=run.final_image,
        variant_images=run.variant_images,
        builds=run.builds,
    )
    return metadata, results


def execute(output, config):
    control = Run(
        "checker",
        args_for(output, config["timeouts"]),
        log_dir=output / "logs" / "_run",
        report_root=output,
        quiet=True,
    )
    started = datetime.now(timezone.utc)
    engine = None
    rows = []
    environments = []
    try:
        version = require(control.docker("version", "--format", "{{json .Server}}"))
        raw_engine = json.loads(version)
        keys = ("Version", "Os", "Arch")
        if not isinstance(raw_engine, dict) or any(
            not isinstance(raw_engine.get(key), str) or not raw_engine[key] for key in keys
        ):
            raise ValueError("Docker returned incomplete server metadata")
        engine = {key.lower(): raw_engine[key] for key in keys}
    except Exception as exc:
        control.record("docker", "ERROR", reason=f"{type(exc).__name__}: {exc}")
        rows.append(row(control.checks[-1]))

    for env in config["environments"]:
        print(f"Среда {env['id']}: {env['base_image']}", flush=True)
        base = None
        environment = dict(
            id=env["id"],
            base_image=env["base_image"],
            required=env["required"],
            availability="not_checked",
            base=None,
            apps=[],
        )
        environments.append(environment)
        if engine is None:
            reason = "Docker preflight failed"
            log_path = rows[0]["log_path"]
        else:
            control.begin()
            try:
                base = control.inspect_image(env["base_image"])
            except Exception as exc:
                environment["availability"] = "error"
                control.record(
                    "availability", "ERROR", reason=f"{type(exc).__name__}: {exc}"
                )
            else:
                environment["availability"] = (
                    "available" if base is not None else "missing"
                )
                if base is None:
                    control.record(
                        "availability",
                        "SKIP",
                        reason="Base image is not available locally",
                    )
            if base is None:
                result = row(control.checks[-1], env)
                rows.append(result)
                reason, log_path = result["reason"], result["log_path"]
        environment["base"] = base
        for app in config["apps"]:
            if base is None:
                rows.extend(
                    row(item, env, app)
                    for item in skipped(app["profile"], reason, log_path)
                )
                continue
            metadata, results = execute_app(output, config, env, app, base)
            environment["apps"].append(metadata)
            rows.extend(results)
            summary = ", ".join(
                f"{item['check_id']} {item['status']}" for item in results
            )
            print(f"  {app['id']}: {summary}", flush=True)

    counts = {
        status: sum(item["status"] == status for item in rows) for status in STATUSES
    }
    required_skipped = any(
        item["required"] and item["status"] == "SKIP" for item in rows
    )
    exit_code = 2 if counts["ERROR"] or required_skipped else int(bool(counts["FAIL"]))
    performed = counts["PASS"] + counts["FAIL"]
    return dict(
        run_id=control.id,
        started_at=started.isoformat(),
        finished_at=datetime.now(timezone.utc).isoformat(),
        host={
            "os": platform.platform(),
            "architecture": platform.machine(),
            "python": platform.python_version(),
        },
        docker=engine,
        profiles=[app["profile"] for app in config["apps"]],
        exit_code=exit_code,
        counts=counts,
        pass_rate=counts["PASS"] / performed if performed else None,
        environments=environments,
        checks=rows,
    )


def cell(value, *, limit=160):
    if value is None:
        return "—"
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    text = " ".join(text.split())
    if len(text) > limit:
        text = f"{text[:limit - 1]}…"
    return text.replace("&", "&amp;").replace("<", "&lt;").replace("|", "&#124;")


def markdown(report):
    rate = (
        "не определена" if report["pass_rate"] is None else f"{report['pass_rate']:.1%}"
    )
    counts = ", ".join(
        f"{status} {count}" for status, count in report["counts"].items()
    )
    engine = report["docker"]
    docker_version = (
        "недоступен"
        if engine is None
        else f"{engine['version']} ({engine['os']}/{engine['arch']})"
    )
    lines = [
        "# Отчёт проверки контейнеров",
        "",
        f"Прогон `{report['run_id']}`, {report['started_at']}. Код завершения **{report['exit_code']}**.",
        "",
        f"Хост {report['host']['os']} ({report['host']['architecture']}), "
        f"Python {report['host']['python']}, Docker {docker_version}.",
        "",
        f"{counts}. Доля успешных среди выполненных проверок — {rate}.",
        "",
    ]
    incomplete = [env["id"] for env in report["environments"] if env["availability"] != "available"]
    if incomplete:
        lines += [f"Базы без выполненных проверок — {', '.join(incomplete)}.", ""]
    lines += [
        ("Результаты относятся к указанным сборкам и выполненным проверкам приложения."
         if "custom" in report.get("profiles", ())
         else "Переданная база представляет учебную среду РЕД ОС. Результаты относятся к выбранным учебным сценариям. Для оценки переноса продукта нужны проверки на его собственной сборке."),
        "",
        "Размеры взяты из поля Size в docker image inspect и приведены в байтах.",
        "",
        "| Среда | База | Доступность | Размер базы, байт |",
        "|---|---|---|---:|",
    ]
    availability = {
        "available": "доступна",
        "missing": "отсутствует",
        "not_checked": "не проверена",
        "error": "ошибка проверки",
    }
    for item in report["environments"]:
        base_size = (item["base"] or {}).get("size_bytes", "—")
        label = "обязательная" if item["required"] else "необязательная"
        lines.append(
            f"| {item['id']} ({label}) | `{item['base_image']}` | "
            f"{availability[item['availability']]} | {base_size} |"
        )
    lines += [
        "",
        "| Среда | Приложение | Проверка | Статус | Ожидалось | Получено | Причина | Время, с | Лог |",
        "|---|---|---|---|---|---|---|---:|---|",
    ]
    for item in report["checks"]:
        fields = [
            cell(item[key])
            for key in (
                "environment_id",
                "app_id",
                "check_id",
                "status",
                "expected",
                "actual",
                "reason",
                "duration_seconds",
            )
        ]
        fields.append(f"[лог]({item['log_path']})" if item["log_path"] else "—")
        lines.append("| " + " | ".join(fields) + " |")
    builds = [
        (env["id"], app["id"], build)
        for env in report["environments"]
        for app in env["apps"]
        for build in app["builds"]
    ]
    if builds:
        lines += [
            "",
            "## Сборки",
            "",
            "| Среда | Приложение | Сборка | Статус | Время, с | Лог |",
            "|---|---|---|---|---:|---|",
        ]
        for env_id, app_id, build in builds:
            lines.append(
                f"| {env_id} | {app_id} | {build['check']} | {build['status']} | "
                f"{build['duration_seconds']} | [лог]({build['log_path']}) |"
            )
    images = []
    for env in report["environments"]:
        for app in env["apps"]:
            if app["image"]:
                images.append((env["id"], app["id"], app["image"]))
            images.extend(
                (env["id"], f"{app['id']} ({variant})", image)
                for variant, image in app["variant_images"].items()
                if image
            )
    if images:
        lines += [
            "",
            "## Конечные образы",
            "",
            "| Среда | Приложение | Размер, байт |",
            "|---|---|---:|",
        ]
        lines.extend(
            f"| {env_id} | {app_id} | {image['size_bytes']} |"
            for env_id, app_id, image in images
        )
    lines += [
        "",
        "Подробные метаданные образов, команды сборки и фактические ответы в [report.json](report.json).",
    ]
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        config = read_config(args.config)
    except (OSError, ValueError, RecursionError) as exc:
        print(f"Ошибка конфигурации: {exc}", file=sys.stderr)
        return 2
    try:
        output = args.output.resolve()
        output.mkdir(parents=True, exist_ok=False)
        report = execute(output, config)
        (output / "report.json").write_text(
            json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        (output / "report.md").write_text(markdown(report), encoding="utf-8")
    except OSError as exc:
        print(f"Ошибка рабочего каталога: {exc}", file=sys.stderr)
        return 2
    print(f"Отчёт: {output / 'report.md'}", flush=True)
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
