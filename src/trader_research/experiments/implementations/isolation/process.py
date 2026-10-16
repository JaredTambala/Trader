"""Host-owned Bubblewrap launch and bounded JSON request/reply transport.

Only interpreter/runtime installations and a filtered Python source snapshot are
mounted read-only. Workspace data, home, credentials and the host network are
absent. This profile is Linux-only and never retries without isolation.
"""

import json
import os
from pathlib import Path
import re
import selectors
import shutil
import subprocess
import sys
import tempfile
import time
import weakref
from typing import Any, Mapping

from .codec import json_default

MAX_FRAME_BYTES = 8_000_000


class IsolationUnavailable(RuntimeError):
    """The required OS profile could not start; trusted execution is not a fallback."""


def _cleanup(process: subprocess.Popen, snapshot: tempfile.TemporaryDirectory) -> None:
    if process.poll() is None:
        process.kill()
    process.wait(timeout=5)
    for stream in (process.stdin, process.stdout):
        if stream is not None:
            stream.close()
    snapshot.cleanup()


class ManagedProcess:
    """One isolated, stateful worker with an explicit close lifecycle.

    A 30-second protocol deadline and frame bound prevent a stuck pipe from
    hanging the host. Full CPU/memory/trial supervision belongs to the separate
    resource-supervision contract; this is not a multi-tenant security service.
    """

    def __init__(self, implementation: Mapping[str, Any], arguments: Mapping[str, Any], *, timeout: float = 30) -> None:
        """Start isolation before any researcher source or factory is evaluated."""
        executable = shutil.which("bwrap")
        if sys.platform != "linux" or executable is None:
            raise IsolationUnavailable("linux_bwrap requires Linux and Bubblewrap with enabled user namespaces")
        self._timeout = timeout
        self._closed = False
        snapshot = tempfile.TemporaryDirectory(prefix="trader-python-runtime-")
        root = Path(__file__).resolve().parents[4]
        snapshot_root = Path(snapshot.name)
        # Copy only Python source. In particular, never bind the checkout, data,
        # .env, Git configuration, docs, artifacts or future replay inputs.
        for package in root.glob("trader*"):
            if package.is_dir():
                for source in package.rglob("*.py"):
                    target = snapshot_root / source.relative_to(root)
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(source.read_bytes())
        command = [executable, "--unshare-all", "--die-with-parent", "--new-session",
                   "--cap-drop", "ALL", "--clearenv", "--tmpfs", "/tmp", "--proc", "/proc", "--dev", "/dev"]
        runtime_paths = {Path(sys.base_prefix), Path(sys.prefix), Path("/usr/lib"), Path("/lib"), Path("/lib64")}
        for path in sorted(runtime_paths, key=lambda p: (len(p.parts), str(p))):
            if path.exists():
                command += ["--ro-bind", str(path.resolve()), str(path)]
        # Resolve only dependencies of the trusted interpreter installation, not
        # researcher code. Bind individual libraries outside the runtime roots.
        extensions = sorted(Path(sys.base_prefix).glob("lib/python*/lib-dynload/*.so"))
        try:
            linked = subprocess.check_output(["/usr/bin/ldd", sys.executable, *map(str, extensions)],
                text=True, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"}, timeout=10)
            libraries = set(re.findall(r"=> (/[^\n]+?) \(", linked))
            for library in sorted(libraries):
                path = Path(library)
                if not any(path.is_relative_to(root) for root in runtime_paths):
                    command += ["--ro-bind", str(path.resolve()), str(path)]
        except (OSError, subprocess.SubprocessError) as exc:
            snapshot.cleanup()
            raise IsolationUnavailable("Cannot resolve trusted interpreter shared libraries") from exc
        worker_source = "/opt/trader-python-source"
        command += ["--ro-bind", str(snapshot_root), worker_source, "--chdir", "/tmp",
                    "--setenv", "PATH", "/usr/bin", "--setenv", "HOME", "/tmp",
                    "--setenv", "OPENBLAS_NUM_THREADS", "1", "--setenv", "OMP_NUM_THREADS", "1",
                    sys.executable, "-I", "-B", "-u", "-c",
                    "import sys; sys.path.insert(0, " + repr(worker_source) + "); "
                    "from trader_research.experiments.implementations.isolation.worker import main; main()"]
        try:
            self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                              stderr=subprocess.DEVNULL, env={}, close_fds=True)
        except OSError as exc:
            snapshot.cleanup()
            raise IsolationUnavailable("Cannot launch linux_bwrap; no trusted-local fallback") from exc
        assert self._process.stdin is not None and self._process.stdout is not None
        self._input, self._output = self._process.stdin, self._process.stdout
        self._finalizer = weakref.finalize(self, _cleanup, self._process, snapshot)
        try:
            os.set_blocking(self._input.fileno(), False)
            os.set_blocking(self._output.fileno(), False)
            self.descriptor = self.request({"operation": "initialize", "implementation": implementation,
                                            "arguments": arguments})
        except Exception as exc:
            self.close()
            raise IsolationUnavailable(f"Managed worker initialization failed: {exc}") from exc

    def request(self, payload: Mapping[str, Any]) -> Any:
        """Exchange one bounded JSON frame; failure kills the worker, never retries code."""
        if self._closed:
            raise RuntimeError("Managed worker is closed")
        encoded = json.dumps(payload, default=json_default, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        if len(encoded) > MAX_FRAME_BYTES:
            raise ValueError("Managed worker input exceeds 8000000-byte frame limit")
        output = bytearray()
        sent = 0
        deadline = time.monotonic() + self._timeout
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(self._input, selectors.EVENT_WRITE)
                selector.register(self._output, selectors.EVENT_READ)
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise RuntimeError("Managed worker protocol deadline exceeded")
                    for key, _ in selector.select(remaining):
                        if key.fileobj is self._input:
                            sent += os.write(key.fd, encoded[sent:])
                            if sent == len(encoded):
                                selector.unregister(self._input)
                        else:
                            chunk = os.read(key.fd, 65536)
                            if not chunk:
                                raise RuntimeError("Managed worker exited before replying; check Bubblewrap, namespace policy and runtime-library installation")
                            output.extend(chunk)
                            if len(output) > MAX_FRAME_BYTES:
                                raise RuntimeError("Managed worker output exceeds frame limit")
                            if b"\n" in output:
                                reply = json.loads(output)
                                if not isinstance(reply, dict) or set(reply) != {"ok", "value"} or type(reply["ok"]) is not bool:
                                    raise RuntimeError("Managed worker returned an invalid envelope")
                                if not reply["ok"]:
                                    raise RuntimeError("Managed worker rejected request: " + str(reply["value"])[:2000])
                                return reply["value"]
        except Exception:
            self.close()
            raise

    def close(self) -> None:
        """Terminate the worker namespace and remove only its owned runtime snapshot."""
        if not self._closed:
            self._closed = True
            self._finalizer()
