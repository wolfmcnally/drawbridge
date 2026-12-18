"""POSIX test-command hang supervision, separate from performance measurement."""

from __future__ import annotations

import contextlib
import math
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from pathlib import Path

INCOMPLETE = 124
DEFAULT_HANG_SECONDS = 1800


def _stop(process: subprocess.Popen[str], grace: float) -> str:
    """Escalate within the one owned group, retaining any cleanup uncertainty."""
    errors = []
    for signum in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(process.pid, signum)
        except ProcessLookupError:
            pass
        except PermissionError as exc:
            errors.append(f"owned group cleanup could not signal {signum}: {exc}")
        if signum == signal.SIGTERM:
            try:
                process.communicate(timeout=grace)
            except subprocess.TimeoutExpired:
                pass
    return "\n".join(errors)


SETTLE_POLL_SECONDS = 0.005


def _group_outstanding(group_id: int, settle: float) -> bool:
    """Whether the child's group still has a member after its leader exited.

    A refused probe is ambiguous. For a few milliseconds after the last member of a
    group exits, and before the system has finished collecting it, this platform refuses
    a signal to that group exactly as it would refuse one to a group the caller may not
    signal. Counting the refusal as a live child reported finished commands as incomplete
    under parallel load. So a refusal is probed again within the cleanup grace: a group
    that turns out to be gone is finished, one that answers is outstanding, and one still
    refusing at the deadline is treated as outstanding, because that cannot be told apart
    from a child that escaped.
    """
    deadline = time.monotonic() + settle
    while True:
        try:
            os.killpg(group_id, 0)
        except ProcessLookupError:
            return False
        except PermissionError:
            if time.monotonic() >= deadline:
                return True
            time.sleep(SETTLE_POLL_SECONDS)
            continue
        return True


def run_command(
    command: Sequence[str],
    *,
    cwd: Path,
    timeout: float = DEFAULT_HANG_SECONDS,
    capture: bool = False,
    cleanup_grace: float = 0.5,
) -> subprocess.CompletedProcess[str]:
    """Return 124 for incomplete work; preserve completed child statuses.

    The monotonic deadline includes child setup/teardown and ignores chatter.
    The child owns a new session: TERM/INT/HUP are forwarded through this
    supervisor; SIGKILL of the supervisor cannot be handled. Startup before
    this process and descendants detaching again need enclosing supervision.
    """
    if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("hang deadline must be finite and positive")
    if isinstance(cleanup_grace, bool) or not math.isfinite(cleanup_grace) or cleanup_grace <= 0:
        raise ValueError("cleanup grace must be finite and positive")
    old_handlers = {}
    process = None
    cancelled = False
    cleaning = False

    def interrupted(_signum: int, _frame: object) -> None:
        nonlocal cancelled
        cancelled = True
        if process is not None and not cleaning:
            raise InterruptedError("supervisor interrupted")

    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            old_handlers[signum] = signal.signal(signum, interrupted)
    try:
        process = subprocess.Popen(
            list(command),
            cwd=cwd,
            text=True,
            start_new_session=True,
            stdout=subprocess.PIPE if capture else None,
            stderr=subprocess.PIPE if capture else None,
        )
        cleanup_detail = ""
        try:
            if cancelled:
                raise InterruptedError("interrupted during child startup")
            stdout, stderr = process.communicate(timeout=timeout)
            code = process.returncode
            if code < 0 or _group_outstanding(process.pid, cleanup_grace):
                cleaning = True
                cleanup_detail = _stop(process, cleanup_grace)
                code = INCOMPLETE
        except (subprocess.TimeoutExpired, InterruptedError, KeyboardInterrupt):
            cleaning = True
            cleanup_detail = _stop(process, cleanup_grace)
            try:
                stdout, stderr = process.communicate(timeout=2)
            except subprocess.TimeoutExpired as exc:
                stdout = exc.output or ""
                stderr = exc.stderr or ""
                if isinstance(stdout, bytes):
                    stdout = stdout.decode(errors="replace")
                if isinstance(stderr, bytes):
                    stderr = stderr.decode(errors="replace")
                stderr += "\noutput drain incomplete; a descendant escaped supervision"
            code = INCOMPLETE
        if code == INCOMPLETE:
            diagnostic = (
                "TEST INCOMPLETE: hang, interruption or outstanding child; correctness unknown"
            )
            if cleanup_detail:
                diagnostic += "\n" + cleanup_detail
            if capture:
                stderr = (stderr or "") + "\n" + diagnostic
            else:
                print(diagnostic, file=sys.stderr, flush=True)
        return subprocess.CompletedProcess(list(command), code, stdout or "", stderr or "")
    finally:
        for signum, handler in old_handlers.items():
            signal.signal(signum, handler)


def pytest_arguments(arguments: Sequence[str]) -> list[str]:
    """Parallelize independent pytest work without multiplying nested pools.

    Explicit pytest worker options remain the diagnostic override. Single-function
    selections and collection do not repay worker startup. Automatic workers use
    the scheduler's CPU-based bound, with an explicit pytest diagnostic override.
    """
    args = list(arguments)
    if args[:2] != ["-m", "pytest"]:
        return args
    selected = [arg for arg in args[2:] if "::" in arg and not arg.startswith("-")]
    explicit = any(
        arg == "-n" or arg.startswith("--numprocesses") or arg.startswith("-n") for arg in args[2:]
    )
    nested = bool(os.environ.get("PYTEST_XDIST_WORKER"))
    if nested:
        # Last option wins, including an inherited explicit automatic worker request.
        return [*args, "-n", "0"]
    if explicit:
        return [*args[:2], "--dist=loadgroup", "--max-worker-restart=0", *args[2:]]
    if "--collect-only" in args or len(selected) == 1:
        return [*args[:2], "-n", "0", *args[2:]]
    return [
        *args[:2],
        "-n",
        "auto",
        "--dist=loadgroup",
        "--max-worker-restart=0",
        *args[2:],
    ]


SCRIPT_SHEBANG = b"#!/usr/bin/env -S uv run --script"
ISOLATED_UV_CACHE_MARKER = "AGENTIC_STARTER_UV_SCRIPT_CACHE_ISOLATED"
TELEMETRY_DIR_ENV = "AGENTIC_STARTER_EXECUTION_TELEMETRY_DIR"


def _default_uv_cache_dir(environment: Mapping[str, str]) -> Path:
    explicit = environment.get("UV_CACHE_DIR")
    if explicit:
        return Path(explicit).expanduser()
    xdg = environment.get("XDG_CACHE_HOME")
    if xdg:
        return Path(xdg).expanduser() / "uv"
    return Path.home() / ".cache" / "uv"


@contextlib.contextmanager
def isolated_script_cache(
    root: Path,
    *,
    base_cache: Path | None = None,
    environment: dict[str, str] | None = None,
) -> Iterator[Path]:
    """Give a test run a disposable `environments-v2` while sharing immutable uv buckets.

    `uv run --script <path>` caches one virtualenv per absolute script path under
    `$UV_CACHE_DIR/environments-v2/` and never auto-prunes deleted paths. Tests that copy
    scripts into throwaway directories would otherwise leak thousands of permanent
    virtualenvs into the machine's shared uv cache. Symlinking the immutable buckets
    (`archive-v0`, wheels, indices, interpreters) keeps runs offline and fast while
    confining ephemeral `environments-v2` directories to a temporary overlay that is
    removed on exit without touching the shared cache.
    """
    env = os.environ if environment is None else environment
    source = base_cache if base_cache is not None else _default_uv_cache_dir(env)
    runtime_root = root / ".kickoff" / "proof-runtime"
    runtime_root.mkdir(parents=True, exist_ok=True)
    overlay = Path(tempfile.mkdtemp(prefix="uv-script-cache-", dir=runtime_root))
    previous_cache = env.get("UV_CACHE_DIR")
    previous_marker = env.get(ISOLATED_UV_CACHE_MARKER)
    try:
        if source.is_dir():
            for entry in source.iterdir():
                if entry.name in (
                    "environments-v2",
                    ".lock",
                    "CACHEDIR.TAG",
                ) or entry.name.startswith(".tmp"):
                    continue
                try:
                    (overlay / entry.name).symlink_to(entry)
                except OSError:
                    continue
        (overlay / "environments-v2").mkdir(exist_ok=True)
        env["UV_CACHE_DIR"] = str(overlay)
        env[ISOLATED_UV_CACHE_MARKER] = "1"
        yield overlay
    finally:
        if previous_cache is None:
            env.pop("UV_CACHE_DIR", None)
        else:
            env["UV_CACHE_DIR"] = previous_cache
        if previous_marker is None:
            env.pop(ISOLATED_UV_CACHE_MARKER, None)
        else:
            env[ISOLATED_UV_CACHE_MARKER] = previous_marker
        shutil.rmtree(overlay, ignore_errors=True)


@contextlib.contextmanager
def isolated_execution_telemetry(
    root: Path, *, environment: dict[str, str] | None = None
) -> Iterator[Path | None]:
    """Confine test-run execution telemetry unless the caller already selected a spool."""
    env = os.environ if environment is None else environment
    if env.get(TELEMETRY_DIR_ENV):
        yield None
        return
    runtime_root = root / ".kickoff" / "proof-runtime"
    runtime_root.mkdir(parents=True, exist_ok=True)
    spool = Path(tempfile.mkdtemp(prefix="telemetry-", dir=runtime_root))
    env[TELEMETRY_DIR_ENV] = str(spool)
    try:
        yield spool
    finally:
        env.pop(TELEMETRY_DIR_ENV, None)
        shutil.rmtree(spool, ignore_errors=True)


def prepare_script_environments(
    root: Path, arguments: Sequence[str], environment: Mapping[str, str] | None = None
) -> list[str]:
    """Build each script tool's cached environment once, before parallel workers start.

    A tool that declares its own dependencies gets an environment the first time it runs.
    Parallel workers that all start such a tool at once build that environment together,
    and each can remove what another is using. Building it here, serially, leaves the
    workers nothing to build. Returns the tools prepared; a tool that cannot be prepared
    is named and left for its own test to report.

    The build lands in whichever cache `environment` selects, the caller's own by default.
    A project that gives each worker a private cache gains nothing from the supervisor's
    build, so each worker passes its own environment here before it runs tools together.
    """
    if "-n" in arguments and arguments[arguments.index("-n") + 1] == "0":
        return []
    prepared = []
    for tool in sorted((root / "bin").glob("*")):
        try:
            if not tool.is_file() or not tool.read_bytes().startswith(SCRIPT_SHEBANG):
                continue
        except OSError:
            continue
        built = subprocess.run(
            ["uv", "sync", "--script", str(tool), "--quiet"],
            capture_output=True,
            text=True,
            env=None if environment is None else dict(environment),
        )
        if built.returncode == 0:
            prepared.append(tool.name)
        else:
            print(
                f"TEST NOTE: could not prepare {tool.name}: {built.stderr.strip()}", file=sys.stderr
            )
    return prepared


def main() -> int:
    import yaml

    root = Path(__file__).resolve().parents[2]
    try:
        manifest = yaml.safe_load((root / "tests/proof-estate.yaml").read_text())
        timeout = manifest["hang_timeout_seconds"]
        if os.environ.pop("DRAWBRIDGE_PRIVATE_TEST_ENV", None) == "1":
            retained = {
                key: value
                for key, value in os.environ.items()
                if key
                in {
                    "PATH",
                    "LANG",
                    "LC_ALL",
                    "DRAWBRIDGE_VELLRIC",
                    "TESSDATA_PREFIX",
                    "TOOLCHAIN_PYTHON",
                    "UV_CACHE_DIR",
                    "PYTEST_XDIST_AUTO_NUM_WORKERS",
                    "PYTEST_XDIST_WORKER",
                    "PYTEST_XDIST_WORKER_COUNT",
                    "PYTEST_XDIST_TESTRUNUID",
                }
            }
            scratch = root / ".kickoff" / "proof-runtime"
            retained.setdefault(
                "TOOLCHAIN_PYTHON",
                str(Path(getattr(sys, "_base_executable", sys.executable)).resolve(strict=True)),
            )
            retained["UV_PYTHON"] = retained["TOOLCHAIN_PYTHON"]
            scratch.mkdir(parents=True, exist_ok=True)
            with (
                tempfile.TemporaryDirectory(prefix="test-home-", dir=scratch) as home,
                tempfile.TemporaryDirectory(prefix="test-tmp-", dir=scratch) as temporary,
            ):
                os.environ.clear()
                os.environ.update(retained)
                os.environ.update(
                    HOME=home, XDG_CONFIG_HOME=str(Path(home) / "config"), TMPDIR=temporary
                )
                os.environ["DRAWBRIDGE_TEST_UV_CACHE_ROOT"] = str(Path(home) / "uv-caches")
                result = run_command(
                    [sys.executable, *pytest_arguments(sys.argv[1:])], cwd=root, timeout=timeout
                )
        else:
            # The private environment gives each worker its own script cache, so only a run
            # outside it shares one cache and needs the environments built before workers start.
            arguments = pytest_arguments(sys.argv[1:])
            with contextlib.ExitStack() as stack:
                if not os.environ.get(ISOLATED_UV_CACHE_MARKER):
                    stack.enter_context(isolated_script_cache(root))
                stack.enter_context(isolated_execution_telemetry(root))
                prepare_script_environments(root, arguments)
                result = run_command([sys.executable, *arguments], cwd=root, timeout=timeout)
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError) as exc:
        print(f"TEST INCOMPLETE: supervisor could not run: {exc}", file=sys.stderr)
        return INCOMPLETE
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
