"""Run one isolated document parser per attempt. No protocol values cross this boundary."""

import os
import signal
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path

MAX_INPUT = 100 << 20
MAX_RESULT = 32 << 20
MODULE = Path(__file__).with_name("parse.py")


class ConversionError(Exception):
    def __init__(self, reason="convert"):
        self.reason = reason
        super().__init__(reason)


def read_result(path, limit):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        info = os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or not 0 < info.st_size <= limit:
            raise ConversionError()
        data = stream.read(limit + 1)
        if not data.strip() or len(data) > limit:
            raise ConversionError()
        return data


def memory_pressure(root=Path("/sys/fs/cgroup")):
    """Keep headroom for the session client in a limited private cgroup v2."""
    try:
        if (root / "cgroup.type").read_text().strip() != "domain":
            return False
        limit = int((root / "memory.max").read_text().strip())
        stats = dict(line.split() for line in (root / "memory.stat").read_text().splitlines())
        # File cache is reclaimable. Shared memory includes the scratch tmpfs.
        used = int(stats["anon"]) + int(stats["shmem"])
        return used >= limit - min(512 << 20, limit // 8)
    except (OSError, ValueError, KeyError):
        return False


def run_child(directory, target, limit, deadline, cancelled, *, sizes=()):
    env = {
        "HOME": str(directory),
        "TMPDIR": str(directory),
        "PATH": "/usr/local/bin:/usr/bin:/bin",
        "LANG": "C.UTF-8",
        "HF_HUB_OFFLINE": "1",
        "TRANSFORMERS_OFFLINE": "1",
        "HF_HUB_DISABLE_TELEMETRY": "1",
        "OMP_NUM_THREADS": "4",
        "OPENBLAS_NUM_THREADS": "4",
        "MKL_NUM_THREADS": "4",
        "TOKENIZERS_PARALLELISM": "false",
        "DOCPARSE_MODELS": os.environ.get("DOCPARSE_MODELS", "/opt/models"),
    }
    with subprocess.Popen(
        [sys.executable, "-I", "-B", str(MODULE), target, str(limit), *map(str, sizes)],
        cwd=directory,
        env=env,
        start_new_session=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ) as proc:
        try:
            while True:
                if memory_pressure():
                    raise ConversionError("memory limit")
                if cancelled() or time.time() >= deadline:
                    raise ConversionError("timeout")
                try:
                    status = proc.wait(timeout=0.2)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            # Tesseract and other helpers share this private process group.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        if status == 72:
            raise ConversionError("engine sandbox could not be established")
        if status == 73:
            raise ConversionError("output too large")
        if status != 0:
            raise ConversionError()


def convert_pdf(pdf, target, limit, deadline, cancelled):
    if (
        target not in ("md", "json")
        or not 0 < len(pdf) <= MAX_INPUT
        or b"%PDF-" not in pdf[:1024]
        or limit <= 0
    ):
        raise ConversionError()
    if cancelled() or deadline <= time.time():
        raise ConversionError("timeout")
    limit = min(MAX_RESULT, limit)
    with tempfile.TemporaryDirectory(prefix="docparse-") as workspace:
        root = Path(workspace)
        (root / "source.pdf").write_bytes(pdf)
        run_child(root, target, limit, deadline, cancelled)
        return read_result(root / "result", limit)
