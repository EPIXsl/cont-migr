# Отчёт проверки контейнеров

Прогон `251449c0cbb3`, 2026-12-14T22:42:35.234784+00:00. Код завершения **0**.

Хост Windows-11-10.0.26300-SP0 (AMD64), Python 3.12.10, Docker 29.10.1 (linux/amd64).

PASS 30, FAIL 0, SKIP 0, ERROR 0. Доля успешных среди выполненных проверок — 100.0%.

Переданная база представляет учебную среду РЕД ОС. Результаты относятся к указанным образам и сценариям A, B и C. Для оценки переноса продукта нужны проверки на его собственной сборке.

Размеры взяты из поля Size в docker image inspect и приведены в байтах.

| Среда | База | Доступность | Размер базы, байт |
|---|---|---|---:|
| current (обязательная) | `redos8-current-base:provided` | доступна | 864068105 |
| redos8-micro (необязательная) | `registry.red-soft.ru/redos8c/ubi-micro:practice-pinned` | доступна | 105018412 |
| alt (необязательная) | `registry.basealt.ru/c10f-cert/distroless-base@sha256:45b9355122c1f65eec90df73a91e8b64f0bc2ce980fdbefb10470cb428022a80` | доступна | 11968820 |

| Среда | Приложение | Проверка | Статус | Ожидалось | Получено | Причина | Время, с | Лог |
|---|---|---|---|---|---|---|---:|---|
| current | api | health | PASS | {"status": 200, "body": {"status": "ok"}} | {"status": 200, "body": {"status": "ok"}} | — | 1.578 | [лог](logs/current/api/006-exec.log) |
| current | api | sum | PASS | {"result": 5} | {"status": 200, "body": {"result": 5}} | — | 0.266 | [лог](logs/current/api/007-exec.log) |
| current | api | dns | PASS | {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]} | {"status": 200, "body": {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]}} | — | 0.25 | [лог](logs/current/api/014-exec.log) |
| current | api | tls-trusted | PASS | {"ok": true, "status": 200, "body": "practice tls ok"} | {"status": 200, "body": {"ok": true, "status": 200, "body": "practice tls ok"}} | — | 0.25 | [лог](logs/current/api/015-exec.log) |
| current | api | tls-untrusted | PASS | {"ok": false, "verify_code": [20, 21]} | {"status": 200, "body": {"ok": false, "verify_code": 20, "error": "unable to get local issuer certificate"}} | — | 0.235 | [лог](logs/current/api/016-exec.log) |
| current | native | calculation | PASS | 268435456 | {"exit_code": 0, "checksum": 268435456, "stdout": "n=512 threads=2 checksum=268435456", "stderr": ""} | — | 1.265 | [лог](logs/current/native/006-logs.log) |
| current | processes | sigterm | PASS | {"exit_code": 0, "parent_pid": 1, "worker_stopped_by": "SIGTERM", "worker_exit_code": 0} | {"exit_code": 0, "worker_pid": 7, "stdout": "parent_ready pid=1 worker_pid=7\nworker_ready pid=7\nparent_term signal=SIGTERM worker_pid=7\nworker_stopped pid=7… | — | 1.14 | [лог](logs/current/processes/008-logs.log) |
| current | processes | ffmpeg-missing | PASS | {"exit_code": 127, "stderr": "ffmpeg not found on PATH"} | {"exit_code": 127, "stdout": "", "stderr": "ffmpeg not found on PATH"} | — | 0.719 | [лог](logs/current/processes/012-logs.log) |
| current | processes | ffmpeg-audio | PASS | {"exit_code": 0, "audio_bytes": 1600, "sha256": "a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f"} | {"exit_code": 0, "stdout": "audio_bytes=1600 sha256=a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f", "stderr": "", "audio_bytes": 1600, "sha2… | — | 2.344 | [лог](logs/current/processes/018-logs.log) |
| current | processes | ffmpeg-speech-audio | PASS | {"exit_code": 0, "sample_rate_hz": 16000, "channels": 1, "sample_width_bytes": 2, "frames": 4000, "fragment_durations_ms": [100.0, 150.0], "duration_ms": 250.0… | {"exit_code": 0, "stdout": "{\"sample_rate_hz\": 16000, \"channels\": 1, \"sample_width_bytes\": 2, \"frames\": 4000, \"fragment_durations_ms\": [100.0, 150.0]… | — | 1.843 | [лог](logs/current/processes/022-logs.log) |
| redos8-micro | api | health | PASS | {"status": 200, "body": {"status": "ok"}} | {"status": 200, "body": {"status": "ok"}} | — | 1.75 | [лог](logs/redos8-micro/api/007-exec.log) |
| redos8-micro | api | sum | PASS | {"result": 5} | {"status": 200, "body": {"result": 5}} | — | 0.343 | [лог](logs/redos8-micro/api/008-exec.log) |
| redos8-micro | api | dns | PASS | {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]} | {"status": 200, "body": {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]}} | — | 0.344 | [лог](logs/redos8-micro/api/015-exec.log) |
| redos8-micro | api | tls-trusted | PASS | {"ok": true, "status": 200, "body": "practice tls ok"} | {"status": 200, "body": {"ok": true, "status": 200, "body": "practice tls ok"}} | — | 0.39 | [лог](logs/redos8-micro/api/016-exec.log) |
| redos8-micro | api | tls-untrusted | PASS | {"ok": false, "verify_code": [20, 21]} | {"status": 200, "body": {"ok": false, "verify_code": 20, "error": "unable to get local issuer certificate"}} | — | 0.735 | [лог](logs/redos8-micro/api/017-exec.log) |
| redos8-micro | native | calculation | PASS | 268435456 | {"exit_code": 0, "checksum": 268435456, "stdout": "n=512 threads=2 checksum=268435456", "stderr": ""} | — | 1.812 | [лог](logs/redos8-micro/native/006-logs.log) |
| redos8-micro | processes | sigterm | PASS | {"exit_code": 0, "parent_pid": 1, "worker_stopped_by": "SIGTERM", "worker_exit_code": 0} | {"exit_code": 0, "worker_pid": 8, "stdout": "parent_ready pid=1 worker_pid=8\nworker_ready pid=8\nparent_term signal=SIGTERM worker_pid=8\nworker_stopped pid=8… | — | 1.906 | [лог](logs/redos8-micro/processes/010-logs.log) |
| redos8-micro | processes | ffmpeg-missing | PASS | {"exit_code": 127, "stderr": "ffmpeg not found on PATH"} | {"exit_code": 127, "stdout": "", "stderr": "ffmpeg not found on PATH"} | — | 1.172 | [лог](logs/redos8-micro/processes/014-logs.log) |
| redos8-micro | processes | ffmpeg-audio | PASS | {"exit_code": 0, "audio_bytes": 1600, "sha256": "a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f"} | {"exit_code": 0, "stdout": "audio_bytes=1600 sha256=a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f", "stderr": "", "audio_bytes": 1600, "sha2… | — | 2.094 | [лог](logs/redos8-micro/processes/020-logs.log) |
| redos8-micro | processes | ffmpeg-speech-audio | PASS | {"exit_code": 0, "sample_rate_hz": 16000, "channels": 1, "sample_width_bytes": 2, "frames": 4000, "fragment_durations_ms": [100.0, 150.0], "duration_ms": 250.0… | {"exit_code": 0, "stdout": "{\"sample_rate_hz\": 16000, \"channels\": 1, \"sample_width_bytes\": 2, \"frames\": 4000, \"fragment_durations_ms\": [100.0, 150.0]… | — | 3.187 | [лог](logs/redos8-micro/processes/024-logs.log) |
| alt | api | health | PASS | {"status": 200, "body": {"status": "ok"}} | {"status": 200, "body": {"status": "ok"}} | — | 3.219 | [лог](logs/alt/api/007-exec.log) |
| alt | api | sum | PASS | {"result": 5} | {"status": 200, "body": {"result": 5}} | — | 0.516 | [лог](logs/alt/api/008-exec.log) |
| alt | api | dns | PASS | {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]} | {"status": 200, "body": {"ok": true, "host": "tls-server", "addresses": ["172.18.0.3"]}} | — | 0.375 | [лог](logs/alt/api/015-exec.log) |
| alt | api | tls-trusted | PASS | {"ok": true, "status": 200, "body": "practice tls ok"} | {"status": 200, "body": {"ok": true, "status": 200, "body": "practice tls ok"}} | — | 0.39 | [лог](logs/alt/api/016-exec.log) |
| alt | api | tls-untrusted | PASS | {"ok": false, "verify_code": [20, 21]} | {"status": 200, "body": {"ok": false, "verify_code": 20, "error": "unable to get local issuer certificate"}} | — | 0.375 | [лог](logs/alt/api/017-exec.log) |
| alt | native | calculation | PASS | 268435456 | {"exit_code": 0, "checksum": 268435456, "stdout": "n=512 threads=2 checksum=268435456", "stderr": ""} | — | 1.453 | [лог](logs/alt/native/006-logs.log) |
| alt | processes | sigterm | PASS | {"exit_code": 0, "parent_pid": 1, "worker_stopped_by": "SIGTERM", "worker_exit_code": 0} | {"exit_code": 0, "worker_pid": 7, "stdout": "parent_ready pid=1 worker_pid=7\nworker_ready pid=7\nparent_term signal=SIGTERM worker_pid=7\nworker_stopped pid=7… | — | 1.547 | [лог](logs/alt/processes/009-logs.log) |
| alt | processes | ffmpeg-missing | PASS | {"exit_code": 127, "stderr": "ffmpeg not found on PATH"} | {"exit_code": 127, "stdout": "", "stderr": "ffmpeg not found on PATH"} | — | 1.094 | [лог](logs/alt/processes/013-logs.log) |
| alt | processes | ffmpeg-audio | PASS | {"exit_code": 0, "audio_bytes": 1600, "sha256": "a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f"} | {"exit_code": 0, "stdout": "audio_bytes=1600 sha256=a771e900d7c22703f7c8f8a3499e246f5fe4de1f8245ba9bcf61c102ecb0591f", "stderr": "", "audio_bytes": 1600, "sha2… | — | 1.813 | [лог](logs/alt/processes/019-logs.log) |
| alt | processes | ffmpeg-speech-audio | PASS | {"exit_code": 0, "sample_rate_hz": 16000, "channels": 1, "sample_width_bytes": 2, "frames": 4000, "fragment_durations_ms": [100.0, 150.0], "duration_ms": 250.0… | {"exit_code": 0, "stdout": "{\"sample_rate_hz\": 16000, \"channels\": 1, \"sample_width_bytes\": 2, \"frames\": 4000, \"fragment_durations_ms\": [100.0, 150.0]… | — | 1.422 | [лог](logs/alt/processes/023-logs.log) |

## Сборки

| Среда | Приложение | Сборка | Статус | Время, с | Лог |
|---|---|---|---|---:|---|
| current | api | build | PASS | 25.157 | [лог](logs/current/api/001-build.log) |
| current | api | tls-fixture-build | PASS | 0.953 | [лог](logs/current/api/009-build.log) |
| current | native | build | PASS | 0.906 | [лог](logs/current/native/001-build.log) |
| current | processes | build | PASS | 0.922 | [лог](logs/current/processes/001-build.log) |
| current | processes | audio-build | PASS | 0.953 | [лог](logs/current/processes/013-build.log) |
| redos8-micro | api | build | PASS | 1.203 | [лог](logs/redos8-micro/api/001-build.log) |
| redos8-micro | api | tls-fixture-build | PASS | 0.984 | [лог](logs/redos8-micro/api/010-build.log) |
| redos8-micro | native | build | PASS | 1.813 | [лог](logs/redos8-micro/native/001-build.log) |
| redos8-micro | processes | build | PASS | 1.75 | [лог](logs/redos8-micro/processes/001-build.log) |
| redos8-micro | processes | audio-build | PASS | 2.5 | [лог](logs/redos8-micro/processes/015-build.log) |
| alt | api | build | PASS | 2.422 | [лог](logs/alt/api/001-build.log) |
| alt | api | tls-fixture-build | PASS | 1.797 | [лог](logs/alt/api/010-build.log) |
| alt | native | build | PASS | 1.797 | [лог](logs/alt/native/001-build.log) |
| alt | processes | build | PASS | 1.328 | [лог](logs/alt/processes/001-build.log) |
| alt | processes | audio-build | PASS | 1.359 | [лог](logs/alt/processes/014-build.log) |

## Конечные образы

| Среда | Приложение | Размер, байт |
|---|---|---:|
| current | api | 864108922 |
| current | native | 864118782 |
| current | processes | 864100181 |
| current | processes (audio) | 1468612998 |
| redos8-micro | api | 143236105 |
| redos8-micro | native | 109033294 |
| redos8-micro | processes | 143227696 |
| redos8-micro | processes (audio) | 450048222 |
| alt | api | 52369266 |
| alt | native | 15806380 |
| alt | processes | 52304461 |
| alt | processes (audio) | 199253685 |

Подробные метаданные образов, команды сборки и фактические ответы в [report.json](report.json).
