import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import checker
from apps import custom
from apps.api.app import Handler
from apps.api import check as api
from apps.check_support import LABEL, ROOT, Run
from apps.processes import check as processes


class ConfigTests(unittest.TestCase):
    def assert_rejected(self, edit, field):
        data = json.loads((ROOT / "configs/local.json").read_text(encoding="utf-8"))
        edit(data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            path.write_text(json.dumps(data), encoding="utf-8")
            with self.assertRaisesRegex(checker.ConfigError, field):
                checker.read_config(path)

    def test_requires_an_obligatory_environment(self):
        self.assert_rejected(
            lambda data: data["environments"][0].update(required=False),
            "at least one required environment",
        )

    def test_rejects_an_unsupported_timeout(self):
        self.assert_rejected(
            lambda data: data["timeouts"].update(build=10**100), r"timeouts\.build"
        )

    def test_rejects_duplicate_environment_ids(self):
        self.assert_rejected(
            lambda data: data["environments"][1].update(id="current"), "duplicate id"
        )

    def test_custom_check_requires_an_argument_list(self):
        self.assert_rejected(
            lambda data: data["apps"][0].update(profile="custom", check_command="python check.py"),
            r"apps\[0\]\.check_command",
        )

    def test_standalone_product_config_and_missing_base(self):
        config = checker.read_config(ROOT / "configs/product.example.json")
        self.assertEqual([app["profile"] for app in config["apps"]], ["custom"])
        with tempfile.TemporaryDirectory() as output, patch.object(
            Run, "docker", return_value=subprocess.CompletedProcess(
                [], 0, '{"Version":"1","Os":"linux","Arch":"amd64"}', ""
            )
        ), patch.object(Run, "inspect_image", return_value=None):
            report = checker.execute(Path(output), config)
        checks = [r for r in report["checks"] if r["check_id"] == "product-check"]
        self.assertEqual([r["status"] for r in checks], ["SKIP", "SKIP"])
        self.assertEqual(report["exit_code"], 2)


class RunTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.run = Run(
            "test", SimpleNamespace(output=Path(directory.name), build_timeout=10), quiet=True
        )

    def test_skips_reference_their_failed_prerequisite(self):
        self.run.record("audio-build", "FAIL", reason="Audio build failed", log_path="logs/build.log")
        self.run.skip_remaining(("ffmpeg-audio", "ffmpeg-speech-audio"))
        for check in self.run.checks[1:]:
            self.assertEqual(check["status"], "SKIP")
            self.assertIn("audio-build", check["reason"])
            self.assertEqual(check["log_path"], "logs/build.log")

    def test_cleanup_removes_the_verified_container_id(self):
        resource_id = "a" * 64
        self.run.resources.append(("container", "run-container"))
        self.run.docker = Mock(side_effect=[
            subprocess.CompletedProcess([], 0, f"{resource_id} {self.run.id}", ""),
            subprocess.CompletedProcess([], 0, "", ""),
        ])
        self.run.cleanup()
        self.run.docker.assert_called_with("container", "rm", "--force", resource_id)
        self.assertIn(LABEL, self.run.docker.call_args_list[0].args[3])
        self.assertFalse(self.run.checks)

    def test_cleanup_keeps_a_resource_owned_by_another_run(self):
        self.run.resources.append(("network", "run-network"))
        self.run.docker = Mock(return_value=subprocess.CompletedProcess([], 0, f"{'b' * 64} another", ""))
        self.run.cleanup()
        self.run.docker.assert_called_once()
        self.assertEqual(self.run.checks[0]["status"], "ERROR")

    def test_docker_launch_error_is_reported_as_a_build_error(self):
        with patch("apps.check_support.subprocess.run", side_effect=FileNotFoundError("docker")):
            self.assertFalse(self.run.build("test-image:local", "."))
        self.assertEqual(self.run.builds[0]["status"], "ERROR")
        self.assertEqual(self.run.checks[0]["status"], "ERROR")
        self.assertTrue((self.run.output / self.run.checks[0]["log_path"]).is_file())


class ProfileTests(unittest.TestCase):
    def test_product_check_distinguishes_mismatch_and_tool_error(self):
        for code, expected_status in [(0, "PASS"), (1, "FAIL"), (2, "ERROR")]:
            with self.subTest(code=code), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                run = Run("product", SimpleNamespace(output=root, test_timeout=2,
                          check_command=["/opt/check", "input with spaces"]),
                          build_spec=(root, root / "Dockerfile", None), quiet=True)
                run.build_app = Mock(return_value=True)
                run.inspect_image = Mock(return_value={"id": "test"})
                run.create = Mock()
                run.start = Mock(return_value=None)
                run.docker = Mock(side_effect=[
                    subprocess.CompletedProcess([], 0, str(code), ""),
                    subprocess.CompletedProcess([], 0, "result from product", ""),
                ])
                custom.verify(run)
                self.assertEqual(run.checks[0]["status"], expected_status)
                self.assertEqual(run.checks[0]["actual"]["exit_code"], code)
                self.assertEqual(run.create.call_args.args[-4:],
                                 ("--entrypoint", "/opt/check", run.image, "input with spaces"))

    def test_api_rejects_an_invalid_request_target(self):
        handler = Handler.__new__(Handler)
        handler.path = "http://["
        handler.send_json = Mock()
        handler.do_GET()
        handler.send_json.assert_called_once_with(400, {"error": "invalid request target"})

    def test_process_checks_continue_without_an_audio_image(self):
        run = Mock()
        run.args.prepared_image = None
        run.args.prepared_audio_image = None
        run.build_app.side_effect = [True, False]
        with (
            patch.object(processes, "check_sigterm") as sigterm,
            patch.object(processes, "check_audio") as audio,
            patch.object(processes, "check_speech_audio") as speech,
        ):
            processes.verify(run)
        sigterm.assert_called_once_with(run)
        audio.assert_called_once_with(run, run.image, missing=True)
        speech.assert_not_called()

    def test_health_failure_reports_the_actual_reply(self):
        run = Mock()
        run.args.prepared_image = "api:prepared"
        run.args.ready_timeout = 1
        run.start.return_value = None
        reply = {"status": 503, "body": {"status": "starting"}}

        def single_probe(timeout, probe):
            return probe(timeout)

        with (
            patch.object(api, "get", return_value=reply),
            patch.object(api, "wait_ready", side_effect=single_probe),
            patch.object(api, "verify_network") as network,
        ):
            api.verify(run)
        run.check.assert_called_once_with(
            "health", {"status": 200, "body": {"status": "ok"}}, reply, False, "API readiness timed out"
        )
        network.assert_not_called()


if __name__ == "__main__":
    unittest.main()
