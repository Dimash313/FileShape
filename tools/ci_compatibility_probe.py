"""CI-only controlled probes; no service, user files, network or credentials.
The telemetry negative control deliberately exercises the incompatible pair
in an isolated venv. Native output is from generated digital silence only.
No existing regression or security limit is changed by these probes.
"""
import importlib.metadata
import json
import os
from pathlib import Path
import resource
import subprocess
import sys
import tempfile
import wave


def telemetry(expected):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    app = FastAPI()

    @app.get("/health")
    def health():
        return {"ok": True}

    versions = {p: importlib.metadata.version(p) for p in
                ("fastapi", "opentelemetry-api", "starlette", "httpx")}
    try:
        with TestClient(app) as client:
            result = client.get("/health")
            if result.status_code != 200 or result.json() != {"ok": True}:
                raise AssertionError("unexpected health response")
    except TypeError as exc:
        message = str(exc)
        if "get_logger()" not in message or "positional argument" not in message:
            raise
        print("TELEMETRY_PROBE", json.dumps({"versions": versions, "result": "incompatible", "error": message}), flush=True)
        if expected != "incompatible":
            raise
    else:
        print("TELEMETRY_PROBE", json.dumps({"versions": versions, "result": "compatible", "status": 200}), flush=True)
        if expected != "compatible":
            raise AssertionError("expected incompatibility was not reproduced")


def worker_limits():
    # Match the current api.worker_runner._resource_limits exactly.
    resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (47, 48))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))


def audio():
    from api.worker_runner import _worker_environment

    print("AUDIO_PROBE_ENV", json.dumps({"cpus": len(os.sched_getaffinity(0)),
          "python": sys.version.split()[0]}), flush=True)
    with tempfile.TemporaryDirectory(prefix="fileshape-ci-synthetic-") as folder:
        source = Path(folder) / "source.wav"
        with wave.open(str(source), "wb") as writer:
            writer.setnchannels(1)
            writer.setsampwidth(2)
            writer.setframerate(16000)
            writer.writeframes(b"\0" * 32000)
        fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            for limited in (False, True):
                stage_fd, stage = tempfile.mkstemp(suffix=".mp3", dir=folder)
                os.close(stage_fd)
                command = ["ffmpeg", "-nostdin", "-hide_banner", "-loglevel", "error", "-y",
                           "-protocol_whitelist", "file,pipe", "-i", f"/proc/self/fd/{fd}",
                           "-map", "0:a:0", "-vn", "-sn", "-dn", "-map_metadata", "-1",
                           "-map_chapters", "-1", "-t", "600", "-fs", str(44 * 1024**2),
                           "-c:a", "libmp3lame", "-b:a", "128k", stage]
                # File-backed capture, log only a bounded prefix of synthetic
                # diagnostics; no native logs from real uploads are exposed.
                with tempfile.TemporaryFile(dir=folder) as errors:
                    result = subprocess.run(command, stdin=subprocess.DEVNULL,
                                            stdout=subprocess.DEVNULL, stderr=errors,
                                            pass_fds=(fd,), timeout=65, check=False,
                                            env=_worker_environment(),
                                            preexec_fn=worker_limits if limited else None)
                    errors.seek(0)
                    diagnostic = errors.read(2048).decode("utf-8", errors="replace")
                print("AUDIO_PROBE", json.dumps({"limited": limited,
                      "returncode": result.returncode, "bytes": Path(stage).stat().st_size,
                      "stderr": diagnostic.replace(folder, "<synthetic>")}), flush=True)
        finally:
            os.close(fd)
    # This comparison reports evidence, not a waiver: the original signed HTTP
    # test and full mandatory suite run separately and fail normally.


if __name__ == "__main__":
    if sys.argv[1:] in (["telemetry", "compatible"], ["telemetry", "incompatible"]):
        telemetry(sys.argv[2])
    elif sys.argv[1:] == ["audio"]:
        audio()
    else:
        raise SystemExit("usage: ci_compatibility_probe.py telemetry compatible|incompatible OR audio")
