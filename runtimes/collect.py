"""Copy executables, the Python standard library and non-glibc ELF dependencies."""

import os
import re
import shutil
import ssl
import subprocess
import sys
from pathlib import Path

NEEDED = re.compile(r"\(NEEDED\).*\[(.*?)\]")
SEARCH_PATH = re.compile(r"\((?:RUNPATH|RPATH)\).*\[(.*?)\]")
GLIBC = re.compile(
    r"(lib(c|m|dl|pthread|resolv|rt|anl|util|mvec|BrokenLocale)\.so\.\d+|ld-linux.*)"
)


def command(*args):
    return subprocess.check_output(
        args, text=True, env={**os.environ, "LC_ALL": "C"}
    ).strip()


def copy(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)


def is_elf(path):
    with path.open("rb") as stream:
        return stream.read(4) == b"\x7fELF"


def library_index():
    index = {}
    for line in command("ldconfig", "-p").splitlines():
        if match := re.search(r"^\s*(\S+) \([^)]*x86-64[^)]*\) => (.+)$", line):
            index.setdefault(match[1], Path(match[2]))
    return index


def collect(mode, output):
    runtime = output / "opt/practice"
    first = Path("/usr/bin/python3" if mode == "python" else "/usr/bin/ffmpeg")
    if mode == "native":
        first = Path("/tmp/app2_native_cpu")
    executables = [first, first.with_name("ffprobe")] if mode == "audio" else [first]
    for executable in executables:
        copy(executable, runtime / "bin" / executable.name)
    pending = executables.copy()
    if mode == "python":
        version = f"{sys.version_info.major}.{sys.version_info.minor}"
        for root in (
            Path(f"/usr/lib/python{version}"),
            Path(f"/usr/lib64/python{version}"),
        ):
            if not root.is_dir():
                continue
            shutil.copytree(
                root,
                output / root.relative_to("/"),
                symlinks=True,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(
                    "__pycache__", "site-packages", "test", "tests"
                ),
            )
            pending.extend(
                path for path in root.glob("lib-dynload/*.so") if is_elf(path)
            )
        if not os.environ.get("PRACTICE_BASE_CA"):
            cafile = ssl.get_default_verify_paths().cafile
            if not cafile:
                raise RuntimeError("Builder has no CA bundle")
            copy(Path(cafile), runtime / "ca-bundle.crt")
    index = library_index()
    copied = {}
    base_libraries = set()
    provided = set(os.environ.get("PRACTICE_BASE_LIBRARIES", "").split())
    for path in pending:
        source = path.resolve()
        dynamic = command("readelf", "-dW", str(source))
        locations = [
            Path(
                folder.replace("${ORIGIN}", str(source.parent)).replace(
                    "$ORIGIN", str(source.parent)
                )
            )
            for entry in SEARCH_PATH.findall(dynamic)
            for folder in entry.split(":")
        ]
        for name in NEEDED.findall(dynamic):
            if GLIBC.fullmatch(name) or name in provided:
                base_libraries.add(name)
                continue
            if name in copied:
                continue
            library = next(
                (folder / name for folder in locations if (folder / name).is_file()),
                index.get(name),
            )
            if library is None:
                raise RuntimeError(
                    f"{path} requires {name}, not present in the builder library cache"
                )
            copy(library, runtime / "lib" / name)
            copied[name] = library.resolve()
            pending.append(library)
    print("Provided by candidate:", ", ".join(sorted(base_libraries)))
    if mode in ("python", "audio"):
        for executable in executables:
            copied[executable.name] = executable.resolve()
    for name, path in sorted(copied.items()):
        package = command(
            "rpm", "-qf", "--qf", "%{NAME}-%{VERSION}-%{RELEASE} %{LICENSE}", str(path)
        )
        print(f"{name}\t{path}\t{package}")


if __name__ == "__main__":
    collect(sys.argv[1], Path(sys.argv[2]))
