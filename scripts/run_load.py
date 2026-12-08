"""Bounded Locust experiment on a newly created loopback server and temporary DB."""
import argparse
import csv
from contextlib import closing
from datetime import datetime, timezone
import importlib.metadata
import json
import logging
import os
from pathlib import Path
import platform
import sqlite3
import subprocess
import sys
import tempfile
from threading import Thread
from time import perf_counter

from werkzeug.serving import make_server

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from task_api import create_app


def run_profile(users, seconds, output):
    prefix = output / f"users-{users}"
    with tempfile.TemporaryDirectory(prefix="task-api-load-") as temporary:
        database = Path(temporary) / "tasks.sqlite3"
        app = create_app({"DATABASE": str(database)})
        app.logger.setLevel(logging.ERROR)
        logging.getLogger("werkzeug").setLevel(logging.ERROR)
        server = make_server("127.0.0.1", 0, app, threaded=True)
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        started = perf_counter()
        try:
            with prefix.with_suffix(".log").open("w", encoding="utf-8") as log:
                result = subprocess.run([sys.executable, "-m", "locust", "-f", "performance/locustfile.py",
                    "--host", f"http://127.0.0.1:{server.server_port}", "--headless", "--users", str(users),
                    "--spawn-rate", str(min(users, 5)), "--run-time", f"{seconds}s", "--stop-timeout", "10",
                    "--csv", str(prefix), "--csv-full-history", "--html", str(prefix.with_suffix(".html")),
                    "--only-summary", "--exit-code-on-error", "1"], cwd=ROOT, stdout=log,
                    stderr=subprocess.STDOUT, timeout=seconds + 40)
        finally:
            server.shutdown()
            thread.join(timeout=5)
            server.server_close()
        elapsed = perf_counter() - started
        assert not thread.is_alive(), "The isolated load server did not stop"
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as db:
            integrity = {"sqlite_integrity": db.execute("PRAGMA integrity_check").fetchone()[0],
                "foreign_key_errors": len(db.execute("PRAGMA foreign_key_check").fetchall()),
                "users": db.execute("SELECT COUNT(*) FROM users").fetchone()[0],
                "sessions": db.execute("SELECT COUNT(*) FROM sessions").fetchone()[0],
                "remaining_tasks": db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]}
    with Path(str(prefix) + "_stats.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    aggregate = next(row for row in rows if row["Name"] == "Aggregated")
    metrics = {"requests": int(aggregate["Request Count"]), "failures": int(aggregate["Failure Count"]),
        "requests_per_second": float(aggregate["Requests/s"]), "p95_ms": float(aggregate["95%"]),
        "p99_ms": float(aggregate["99%"]), "mean_ms": float(aggregate["Average Response Time"])}
    required = {("POST", "/users"), ("POST", "/auth/login"), ("POST", "/tasks"),
        ("PATCH", "/tasks/[id]"), ("GET", "/tasks/[id]"), ("GET", "/tasks?completed=true"),
        ("DELETE", "/tasks/[id]"), ("GET", "/tasks/[deleted]")}
    observed = {(row["Type"], row["Name"]) for row in rows if int(row["Request Count"]) > 0}
    accepted = (result.returncode == 0 and metrics["requests"] > 0 and metrics["failures"] == 0
        and required <= observed and integrity == {"sqlite_integrity": "ok", "foreign_key_errors": 0,
            "users": users, "sessions": users, "remaining_tasks": 0})
    return {"users": users, "configured_seconds_including_ramp_up": seconds,
        "wall_seconds_including_process_startup": round(elapsed, 2), "locust_exit_code": result.returncode,
        **metrics, "integrity": integrity, "all_workload_steps_observed": required <= observed,
        "functional_validity": "passed" if accepted else "failed"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--users", nargs="+", type=int, default=[1, 5, 10])
    parser.add_argument("--seconds", type=int, default=30)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "reports/load")
    args = parser.parse_args()
    if not 5 <= args.seconds <= 120 or len(set(args.users)) != len(args.users) or not all(1 <= u <= 20 for u in args.users):
        parser.error("Use distinct user counts 1..20 and duration 5..120 seconds")
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    results = []
    for users in args.users:
        record = run_profile(users, args.seconds, output)
        results.append(record)
        print(json.dumps(record), flush=True)
    report = {"captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "environment": {"python": platform.python_version(), "platform": platform.platform(),
            "logical_cpus": os.cpu_count(), "flask": importlib.metadata.version("flask"),
            "sqlite": sqlite3.sqlite_version, "locust": importlib.metadata.version("locust")},
        "server": "isolated threaded Werkzeug development server, loopback only",
        "model": "closed loop, unique user accounts, CRUD and filtered read, 0.1-0.3s think time",
        "timings_are_production_sla": False, "profiles": results}
    (output / "load-summary.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    if not all(row["functional_validity"] == "passed" for row in results):
        raise SystemExit("Load experiment failed functional or DB-integrity criteria; inspect the saved report")


if __name__ == "__main__":
    main()
