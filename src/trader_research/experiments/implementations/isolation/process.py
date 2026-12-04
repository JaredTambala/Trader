"""Host-owned Bubblewrap launch and bounded JSON request/reply transport.

Only interpreter/runtime installations and a filtered Python source snapshot are
mounted read-only. Workspace data, home, credentials and the host network are
absent. This profile is Linux-only and never retries without isolation.
"""

import ctypes
import json
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import threading
from uuid import uuid4
import weakref
from typing import Any, Mapping

from .diagnostics import WorkerDiagnostics
from .codec import json_default
from .supervision import ExecutionLimits, ManagedExecutionError, WorkerFailure

MAX_FRAME_BYTES = 8_000_000


class IsolationUnavailable(RuntimeError):
    """The required OS profile could not start; trusted execution is not a fallback."""


def _signal_init(fd: int, sig: int) -> None:
    """Signal the pinned process even on Python builds without the Linux wrapper."""
    if hasattr(signal, "pidfd_send_signal"):
        signal.pidfd_send_signal(fd, sig)
        return
    # uv's portable Python can be built against headers predating this API.
    # Linux assigns __NR_pidfd_send_signal = 424 on both native 64-bit ABIs.
    if sys.maxsize <= 2**32 or os.uname().machine not in {"x86_64", "aarch64"}:
        raise IsolationUnavailable("Managed workers require pidfd_send_signal")
    libc = ctypes.CDLL(None, use_errno=True)
    if libc.syscall(424, fd, int(sig), None, 0) == -1:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))


class _Namespace:
    """Pin Bubblewrap's namespace init before sending any researcher code."""

    def __init__(self) -> None:
        self._fd: int | None = None
        self._lock = threading.Lock()

    def launch(self, command: list[str], timeout: float) -> subprocess.Popen:
        """Return a supervised monitor or tear down the incomplete launch."""
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb") as info:
            with os.fdopen(writer, "wb"):
                monitor = subprocess.Popen(
                    [command[0], "--info-fd", str(writer), *command[1:]],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env={}, close_fds=True, pass_fds=(writer,),
                )
            try:
                self._bind(monitor, info.fileno(), timeout)
            except BaseException:
                # No researcher payload has been sent. EOF lets a started worker exit.
                try:
                    monitor.communicate(timeout=5)
                except subprocess.TimeoutExpired:
                    monitor.kill()
                    monitor.communicate(timeout=5)
                raise
        return monitor

    def _bind(self, monitor: subprocess.Popen, info: int, timeout: float) -> None:
        """Read only the trusted launch pipe and check ownership before retaining a pidfd."""
        deadline = time.monotonic() + timeout
        payload = bytearray()
        with selectors.DefaultSelector() as selector:
            selector.register(info, selectors.EVENT_READ)
            while not payload.rstrip().endswith(b"}"):
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not selector.select(remaining):
                    raise IsolationUnavailable("Bubblewrap worker identity timed out")
                chunk = os.read(info, 4096)
                if not chunk or len(payload) + len(chunk) > 4096:
                    raise IsolationUnavailable("Bubblewrap did not identify its worker")
                payload.extend(chunk)
        identity = json.loads(payload)
        pid = identity.get("child-pid") if isinstance(identity, dict) else None
        if type(pid) is not int or pid <= 1:
            raise IsolationUnavailable("Invalid Bubblewrap worker identity")
        fd = os.open(f"/proc/{pid}", os.O_RDONLY | os.O_DIRECTORY)
        try:
            status = Path(f"/proc/self/fd/{fd}/status").read_text()
            parent = re.search(r"^PPid:\s+(\d+)$", status, re.MULTILINE)
            namespace = re.search(r"^NSpid:[ \t]+(.+)$", status, re.MULTILINE)
            if (not parent or int(parent[1]) != monitor.pid or monitor.poll() is not None
                    or not namespace or namespace[1].split()[-1] != "1"):
                raise IsolationUnavailable("Worker is not the monitored namespace init")
            _signal_init(fd, 0)
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd

    def stop(self) -> None:
        """Terminate init once and let the live monitor collect it."""
        with self._lock:
            if self._fd is None:
                return
            try:
                _signal_init(self._fd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            os.close(self._fd)
            self._fd = None


def _cleanup(process: subprocess.Popen, snapshot: tempfile.TemporaryDirectory, namespace: _Namespace) -> None:
    namespace.stop()
    process.wait(timeout=5)
    for stream in (process.stdin, process.stdout, process.stderr):
        if stream is not None:
            stream.close()
    snapshot.cleanup()


class ManagedProcess:
    """One isolated, stateful worker with an explicit close lifecycle.

    Pinned wall, per-process address-space/CPU, protocol and diagnostic budgets
    constrain each attempt. Failures retain bounded evidence and never retry.
    This is not an aggregate process-tree memory or multi-tenant security service.
    """

    def __init__(self, implementation: Mapping[str, Any], arguments: Mapping[str, Any],
                 *, deadline: float | None = None) -> None:
        """Start isolation before any researcher source or factory is evaluated."""
        self._deadline = deadline
        self.attempt_id = str(uuid4())
        self._runtime_diagnostics = WorkerDiagnostics(self.attempt_id)
        self._runtime_diagnostics.emit("worker.launching", "Preparing isolated managed worker")
        try:
            self._start(implementation, arguments)
        except BaseException:
            if hasattr(self, "_finalizer"):
                self.close()
            self._runtime_diagnostics.failed("launch_failed")
            raise

    def _start(self, implementation: Mapping[str, Any], arguments: Mapping[str, Any]) -> None:
        self._remaining_budget(10)
        executable = shutil.which("bwrap")
        if sys.platform != "linux" or executable is None:
            self._runtime_diagnostics.failed("isolation_unavailable")
            raise IsolationUnavailable("linux_bwrap requires Linux and Bubblewrap with enabled user namespaces")
        self.limits = ExecutionLimits.from_dict(implementation["resource_bounds"])
        self._timeout = self.limits.request_timeout_seconds
        self._runtime_diagnostics.emit("worker.budgets", "Pinned worker supervision budgets",
            request_timeout_seconds=self.limits.request_timeout_seconds,
            wall_time_seconds=self.limits.wall_time_seconds, memory_bytes=self.limits.memory_bytes,
            cpu_seconds=self.limits.cpu_seconds, max_output_bytes=self.limits.max_output_bytes,
            max_diagnostic_bytes=self.limits.max_diagnostic_bytes)
        self.failure: WorkerFailure | None = None
        self._request_index = 0
        self._operation = "initialize"
        self._diagnostics = bytearray()
        self._diagnostic_count = 0
        self._lock = threading.RLock()
        self._cancelled = threading.Event()
        self._cancel_code = "cancelled"
        self._closed = False
        snapshot = tempfile.TemporaryDirectory(prefix="trader-python-runtime-")
        root = Path(__file__).resolve().parents[4]
        snapshot_root = Path(snapshot.name)
        # Copy only Python source. In particular, never bind the checkout, data,
        # .env, Git configuration, docs, artifacts or future replay inputs.
        from ..bundles import runtime_python_sources
        for source in runtime_python_sources(root):
            self._remaining_budget(10)
            target = snapshot_root / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(source.read_bytes())
        command = [executable, "--unshare-all", "--die-with-parent", "--new-session", "--as-pid-1",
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
                text=True, stderr=subprocess.DEVNULL, env={"PATH": "/usr/bin:/bin"}, timeout=self._remaining_budget(10))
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
                    "import resource; "
                    f"resource.setrlimit(resource.RLIMIT_AS, ({self.limits.memory_bytes}, {self.limits.memory_bytes})); "
                    f"resource.setrlimit(resource.RLIMIT_CPU, ({self.limits.cpu_seconds}, {self.limits.cpu_seconds})); "
                    "resource.setrlimit(resource.RLIMIT_CORE, (0, 0)); "
                    "import sys; sys.path.insert(0, " + repr(worker_source) + "); "
                    "from trader_research.experiments.implementations.isolation.worker import main; main()"]
        self._namespace = _Namespace()
        try:
            self._process = self._namespace.launch(command, self._remaining_budget(10))
        except (OSError, ValueError, IsolationUnavailable) as exc:
            snapshot.cleanup()
            raise IsolationUnavailable(f"Managed worker initialization failed: {exc}") from exc
        assert self._process.stdin is not None and self._process.stdout is not None and self._process.stderr is not None
        self._input, self._output, self._stderr = self._process.stdin, self._process.stdout, self._process.stderr
        self._finalizer = weakref.finalize(self, _cleanup, self._process, snapshot, self._namespace)
        reference = weakref.ref(self)
        def expire() -> None:
            instance = reference()
            if instance is not None:
                instance.cancel(code="wall_time_exceeded")
        self._timer = threading.Timer(self._remaining_budget(self.limits.wall_time_seconds), expire)
        self._timer.daemon = True
        self._timer.start()
        try:
            os.set_blocking(self._input.fileno(), False)
            os.set_blocking(self._output.fileno(), False)
            os.set_blocking(self._stderr.fileno(), False)
            self.descriptor = self.request({"operation": "initialize", "implementation": implementation,
                                            "arguments": arguments})
            self._runtime_diagnostics.emit("worker.ready", "Managed worker initialized")
        except ManagedExecutionError as exc:
            self.close()
            if exc.failure.code != "worker_lost":
                raise
            raise IsolationUnavailable(f"Managed worker initialization failed: {exc}") from exc

    def _remaining_budget(self, maximum: float) -> float:
        if self._deadline is None:
            return maximum
        remaining = self._deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError("authoring attempt wall budget exhausted; no further worker launch")
        return min(maximum, remaining)

    def request(self, payload: Mapping[str, Any]) -> Any:
        """Execute once; a terminal attempt rejects all further work without retry."""
        with self._lock:
            if self.failure is not None:
                raise ManagedExecutionError(self.failure)
            if self._closed:
                raise RuntimeError("Managed worker is closed")
            self._request_index += 1
            self._operation = str(payload.get("operation", "unknown"))[:32]
            self._runtime_diagnostics.begin_call(self._operation, self._request_index)
            try:
                result = self._exchange(payload)
                self._runtime_diagnostics.completed_call()
                return result
            except ManagedExecutionError:
                raise
            except Exception as exc:
                if self._cancelled.is_set():
                    self._fail(self._cancel_code, "Managed execution cancelled by host")
                if isinstance(exc, (BrokenPipeError, ConnectionResetError)):
                    self._fail("worker_lost", "Managed worker lost before returning a result")
                self._fail("protocol_error", str(exc))

    def _exchange(self, payload: Mapping[str, Any]) -> Any:
        encoded = json.dumps(payload, default=json_default, allow_nan=False, separators=(",", ":")).encode() + b"\n"
        if len(encoded) > MAX_FRAME_BYTES:
            self._fail("input_limit", "Managed worker input exceeds frame limit")
        output = bytearray()
        sent = 0
        deadline = time.monotonic() + self._remaining_budget(self._timeout)
        with selectors.DefaultSelector() as selector:
            selector.register(self._input, selectors.EVENT_WRITE)
            selector.register(self._output, selectors.EVENT_READ)
            selector.register(self._stderr, selectors.EVENT_READ)
            while True:
                if self._cancelled.is_set():
                    self._fail(self._cancel_code, "Managed execution cancelled by host")
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    self._fail("request_timeout", "Managed worker protocol deadline exceeded")
                self._runtime_diagnostics.waiting(process_running=self._process.poll() is None)
                for key, _ in selector.select(min(remaining, 0.05)):
                    if key.fileobj is self._input:
                        sent += os.write(key.fd, encoded[sent:])
                        if sent == len(encoded):
                            selector.unregister(self._input)
                    elif key.fileobj is self._stderr:
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            selector.unregister(self._stderr)
                            continue
                        self._retain_diagnostics(chunk)
                        if self._diagnostic_count > self.limits.max_diagnostic_bytes:
                            self._fail("output_limit", "Managed worker diagnostic output exceeds lifetime budget")
                    else:
                        chunk = os.read(key.fd, 65536)
                        if not chunk:
                            if self._cancelled.is_set():
                                self._fail(self._cancel_code, "Managed execution cancelled by host")
                            self._fail("worker_lost", "Managed worker exited before replying; no result accepted")
                        output.extend(chunk)
                        if len(output) > self.limits.max_output_bytes:
                            self._fail("output_limit", "Managed worker output exceeds frame budget")
                        if b"\n" in output:
                            self._drain_diagnostics()
                            if self._diagnostic_count > self.limits.max_diagnostic_bytes:
                                self._fail("output_limit", "Managed worker diagnostic output exceeds lifetime budget")
                            reply = json.loads(output)
                            if not isinstance(reply, dict) or set(reply) != {"ok", "value"} or type(reply["ok"]) is not bool:
                                self._fail("protocol_error", "Managed worker returned an invalid envelope")
                            if not reply["ok"]:
                                failure = reply["value"]
                                if not isinstance(failure, dict) or set(failure) != {"code", "message"}:
                                    self._fail("protocol_error", "Invalid worker failure envelope")
                                code = failure["code"]
                                if code not in {"memory_limit", "user_exception", "output_limit"}:
                                    self._fail("protocol_error", "Unknown worker failure code")
                                self._fail(code, str(failure["message"]))
                            if self._cancelled.is_set():
                                self._fail(self._cancel_code, "Managed execution cancelled by host")
                            if time.monotonic() >= deadline:
                                self._fail("request_timeout", "Managed worker protocol deadline exceeded")
                            return reply["value"]

    def _retain_diagnostics(self, chunk: bytes) -> None:
        self._diagnostic_count += len(chunk)
        self._diagnostics.extend(chunk[:max(0, 2048 - len(self._diagnostics))])

    def _drain_diagnostics(self) -> None:
        while self._diagnostic_count <= self.limits.max_diagnostic_bytes:
            try:
                chunk = os.read(self._stderr.fileno(), 65536)
            except (BlockingIOError, OSError, ValueError):
                return
            if not chunk:
                return
            self._retain_diagnostics(chunk)

    def _fail(self, code: str, message: str) -> Any:
        self._drain_diagnostics()
        self._close(reason_code=code)
        if self.failure is None:
            self.failure = WorkerFailure(self.attempt_id, code, self._operation, self._request_index,
                message[:1024], bytes(self._diagnostics).decode("utf-8", errors="replace"),
                self._process.returncode, "cancelled" if code == "cancelled" else "failed")
        self._runtime_diagnostics.failed(code, self._process.returncode)
        raise ManagedExecutionError(self.failure)

    def cancel(self, *, code: str = "cancelled") -> None:
        """Interrupt an active or idle attempt and reap its PID namespace, without retry."""
        report_request = not self._closed and not self._cancelled.is_set()
        self._cancel_code = code
        self._cancelled.set()
        self._namespace.stop()
        # Diagnostic delivery must never delay sending the termination signal.
        if report_request:
            self._runtime_diagnostics.emit("worker.cancel_requested", "Host requested worker termination",
                                           reason_code=self._runtime_diagnostics.code(code))
        with self._lock:
            if self._closed:
                return
            try:
                self._fail(code, "Managed execution cancelled by host")
            except ManagedExecutionError:
                pass

    def close(self) -> None:
        """Reap the namespace and release owned files; preserve any failure receipt."""
        self._close(reason_code="host_closed")

    def _close(self, *, reason_code: str) -> None:
        with self._lock:
            if not self._closed:
                self._closed = True
                timer = getattr(self, "_timer", None)
                if timer is not None:
                    timer.cancel()
                self._finalizer()
                self._runtime_diagnostics.emit("worker.exited", "Managed worker namespace reaped",
                    reason_code=self._runtime_diagnostics.code(reason_code), exit_code=self._process.returncode)
