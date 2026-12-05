"""Start the local Timebank Flask app and expiry worker together.

Run from the repository using its virtual-environment Python. Both processes
receive the same development configuration and inherit the terminal output.
"""
from __future__ import annotations

import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parent
DATABASE = "timebank_db"


def stop_children(children: list[tuple[str, subprocess.Popen]]) -> None:
    # Ctrl+C is normally delivered to all processes sharing the console. Give
    # them time to exit; on POSIX, also request termination if still running.
    if os.name != "nt":
        for _, child in children:
            if child.poll() is None:
                try:
                    child.send_signal(signal.SIGINT)
                except ProcessLookupError:
                    pass
    deadline = time.monotonic() + 5
    for _, child in children:
        if child.poll() is None:
            try:
                child.wait(timeout=max(0, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                child.terminate()
    for _, child in children:
        if child.poll() is None:
            try:
                child.wait(timeout=3)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()


def main() -> int:
    for filename in ("app.py", "expiry_worker.py"):
        if not (ROOT / filename).is_file():
            print(f"Missing {filename}; place this launcher in the repository root.", file=sys.stderr)
            return 1

    try:
        from dotenv import load_dotenv
    except ModuleNotFoundError:
        print("Install requirements.txt using the virtual-environment Python first.", file=sys.stderr)
        return 1

    load_dotenv(ROOT / ".env", override=False)
    env = os.environ.copy()
    if env.get("MONGO_DB_NAME", DATABASE) != DATABASE:
        print(f"Refusing to start: MONGO_DB_NAME must be {DATABASE!r}.", file=sys.stderr)
        return 1
    for setting in ("SECRET_KEY", "MONGO_URI"):
        if not env.get(setting, "").strip():
            print(f"Set {setting} in the environment or .env before starting Timebank.", file=sys.stderr)
            return 1

    env["MONGO_DB_NAME"] = DATABASE
    env["FLASK_DEBUG"] = "0"
    for setting in ("FLASK_RUN_FROM_CLI", "WERKZEUG_RUN_MAIN", "WERKZEUG_SERVER_FD"):
        env.pop(setting, None)

    children: list[tuple[str, subprocess.Popen]] = []
    stop_requested = False

    def request_stop(_signum, _frame):
        nonlocal stop_requested
        stop_requested = True

    # Record Ctrl+C without interrupting child creation or the cleanup itself.
    previous_handler = signal.signal(signal.SIGINT, request_stop)
    try:
        print(f"Starting Timebank using {DATABASE}. Press Ctrl+C to stop both processes.", flush=True)
        for name, args in (
            ("Flask", ["app.py"]),
            ("Expiry worker", ["expiry_worker.py", "--interval", "60"]),
        ):
            if stop_requested:
                break
            child = subprocess.Popen([sys.executable, "-u", *args], cwd=ROOT, env=env)
            children.append((name, child))
        while not stop_requested:
            for name, child in children:
                code = child.poll()
                if code is not None and not stop_requested:
                    print(f"{name} exited (code {code}); stopping the other process.", file=sys.stderr)
                    return code or 1
            time.sleep(0.25)
        print("\nStopping Timebank...", flush=True)
        return 0
    except OSError as exc:
        print(f"Could not start Timebank: {exc.__class__.__name__}", file=sys.stderr)
        return 1
    finally:
        try:
            stop_children(children)
        finally:
            signal.signal(signal.SIGINT, previous_handler)


if __name__ == "__main__":
    raise SystemExit(main())
