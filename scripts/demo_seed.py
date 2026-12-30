#!/usr/bin/env python3
"""Seed the disposable BelayPoint demo started by demo-up.sh.

Only Python's standard library is used. Application state comes from real
HTTPS forms and restic commands. Direct writes are limited to documented demo
fixtures: snapshot/lock mtimes, one temporarily corrupted config, a moved
missing repository, and deterministic size-history rows.
"""

import argparse
import hashlib
import html
import json
import os
import re
import sqlite3
import ssl
import stat
import subprocess
import time
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import (
    HTTPCookieProcessor,
    HTTPSHandler,
    Request,
    build_opener,
    urlopen,
)

MIB = 1024 * 1024


def deterministic_bytes(seed: bytes, size: int):
    """Return incompressible, repeatable payload bytes for a demo snapshot."""
    output = bytearray()
    counter = 0
    while len(output) < size:
        output.extend(hashlib.sha256(seed + counter.to_bytes(4, "big")).digest())
        counter += 1
    return bytes(output[:size])


class Demo:
    def __init__(self, work: Path, port: int, ntfy_port: int, project: str):
        self.work = work
        self.port = port
        self.ntfy_port = ntfy_port
        self.project = project
        self.base = f"https://localhost:{port}"
        self.db_path = work / "config" / "belaypoint.db"
        self.password_file = work / "repo-password"
        self.admin_password = os.environ.get("DEMO_ADMIN_PASSWORD", "demo-admin-password")
        self.repo_password = os.environ.get("DEMO_REPO_PASSWORD", "demo-repo-secret")
        context = ssl.create_default_context(cafile=str(work / "config" / "tls" / "ca.crt"))
        self.opener = build_opener(
            HTTPSHandler(context=context),
            HTTPCookieProcessor(CookieJar()),
        )
        self.csrf = ""

    def request(self, path: str, fields: dict[str, str] | None = None):
        data = None if fields is None else urlencode(fields).encode()
        headers = {
            "Origin": self.base,
            "Sec-Fetch-Site": "same-origin",
        }
        if data is not None:
            headers["Content-Type"] = "application/x-www-form-urlencoded"
        request = Request(self.base + path, data=data, headers=headers)
        try:
            with self.opener.open(request, timeout=120) as response:
                return response.status, response.url, response.read().decode()
        except HTTPError as error:
            body = error.read().decode(errors="replace")
            raise RuntimeError(f"{path}: HTTP {error.code}: {body[:800]}") from error

    def get(self, path: str):
        return self.request(path)

    def post(self, path: str, fields: dict[str, str], csrf: bool = True):
        if csrf:
            fields = {"csrf_token": self.csrf, **fields}
        return self.request(path, fields)

    def expect(self, result, *texts: str):
        status, url, body = result
        if status != 200:
            raise RuntimeError(f"unexpected HTTP {status} at {url}")
        for text in texts:
            if text not in body:
                raise RuntimeError(f"missing {text!r} at {url}: {body[:800]}")
        return body

    def refresh_csrf(self):
        body = self.expect(self.get("/"))
        match = re.search(r'name="csrf_token" value="([^"]+)"', body)
        if not match:
            raise RuntimeError("no CSRF token on overview")
        self.csrf = html.unescape(match.group(1))

    def rows(self, sql: str, args=()):
        uri = self.db_path.as_uri() + "?mode=ro"
        with sqlite3.connect(uri, uri=True, timeout=30) as db:
            return db.execute(sql, args).fetchall()

    def wait_for(self, predicate, description: str, timeout: float = 120):
        deadline = time.monotonic() + timeout
        last_error = None
        while time.monotonic() < deadline:
            try:
                if predicate():
                    return
            except (sqlite3.Error, RuntimeError) as error:
                last_error = error
            time.sleep(0.5)
        suffix = f": {last_error}" if last_error else ""
        raise RuntimeError(f"timeout waiting for {description}{suffix}")

    def wait_discovered(self, present: list[str], missing: list[str] | None = None):
        missing = missing or []

        def ready():
            rows = self.rows("SELECT path, missing, usage_bytes FROM repos")
            by_path = {path: (missing_flag, usage) for path, missing_flag, usage in rows}
            for path in present:
                if path not in by_path or by_path[path][0] != 0 or by_path[path][1] is None:
                    return False
            for path in missing:
                if path not in by_path or by_path[path][0] != 1:
                    return False
            return True

        self.wait_for(ready, f"discovery/measurement: present={present}, missing={missing}")

    def scan_done_count(self):
        logs = subprocess.check_output(
            [
                "docker",
                "compose",
                "-f",
                str(self.work / "compose.yml"),
                "-p",
                self.project,
                "logs",
                "--no-color",
                "belaypoint",
            ],
            text=True,
        )
        return logs.count("repository scan: done")

    def rescan(self, present: list[str], missing: list[str] | None = None):
        before = self.scan_done_count()
        self.post("/repos/rescan", {})
        self.wait_for(
            lambda: self.scan_done_count() > before,
            "repository scan to finish",
        )
        self.wait_discovered(present, missing)

    def wait_jobs_idle(self):
        self.wait_for(
            lambda: self.rows("SELECT COUNT(*) FROM jobs WHERE state IN ('queued', 'running')")[0][0] == 0,
            "jobs to finish",
        )

    def latest_job(self):
        row = self.rows("SELECT id, repo, type, state FROM jobs ORDER BY id DESC LIMIT 1")[0]
        return {"id": row[0], "repo": row[1], "type": row[2], "state": row[3]}

    def restic(self, repo: Path, *args: str):
        command = [
            "restic",
            "-r",
            str(repo),
            "--password-file",
            str(self.password_file),
            *args,
        ]
        result = subprocess.run(command, text=True, capture_output=True)
        if result.returncode:
            raise RuntimeError(
                f"restic failed for {repo}: {' '.join(args)}\n{result.stdout}\n{result.stderr}"
            )
        return result.stdout

    def setup(self):
        logs = subprocess.check_output(
            [
                "docker",
                "compose",
                "-f",
                str(self.work / "compose.yml"),
                "-p",
                self.project,
                "logs",
                "belaypoint",
            ],
            text=True,
        )
        match = re.search(r"setup_code=([A-Za-z0-9-]+)", logs)
        if not match:
            raise RuntimeError("setup code not found in BelayPoint log")
        self.expect(self.get("/setup"), "Set up")
        self.expect(
            self.post(
                "/setup",
                {
                    "setup_code": match.group(1),
                    "password": self.admin_password,
                    "confirm": self.admin_password,
                },
                csrf=False,
            ),
            "Overview",
        )
        self.refresh_csrf()
        print("ok setup and unseal")

    def add_users(self):
        for name in ("anna", "ben", "chris"):
            self.expect(
                self.post("/users/add", {"name": name, "password": "demo-user-password"}),
                name,
            )
        print("ok users anna, ben, chris")

    def seed_repositories(self):
        specs = [
            ("anna/website", [(0, "final", 3), (1, "pre-stop", 2), (2, "final", 4)]),
            ("anna/api", [(10, "final", 2)]),
            ("ben/mqtt", [(0, "final", 2), (1, "final", 3)]),
            ("ben/legacy", [(40, "final", 1)]),
            ("chris/archive", [(60, "final", 5), (61, "pre-stop", 4)]),
            ("chris/missing", [(5, "final", 1)]),
        ]
        now = datetime.now(timezone.utc)
        for name, snapshots in specs:
            repo = self.work / "repos" / name
            self.restic(repo, "init")
            source = self.work / "sources" / name
            source.mkdir(parents=True, exist_ok=True)
            for index, (age, tag, size_mib) in enumerate(snapshots):
                payload = f"{name}:{tag}:{index}\n".encode()
                size = size_mib * MIB
                (source / "payload.bin").write_bytes(deterministic_bytes(payload, size))
                snapshot_time = now - timedelta(days=age)
                before = {path.name for path in (repo / "snapshots").iterdir()}
                self.restic(
                    repo,
                    "backup",
                    str(source),
                    "--host",
                    f"demo-host-{index}",
                    "--tag",
                    tag,
                    "--time",
                    snapshot_time.strftime("%Y-%m-%d %H:%M:%S"),
                )
                created = [
                    path for path in (repo / "snapshots").iterdir() if path.name not in before
                ]
                if len(created) != 1:
                    raise RuntimeError(f"expected one new snapshot file in {repo}, got {created}")
                os.utime(created[0], (snapshot_time.timestamp(), snapshot_time.timestamp()))
            print(f"ok restic repository {name} ({len(snapshots)} snapshots)")
        return [name for name, _ in specs]

    def store_password(self, repo: str):
        self.expect(
            self.post("/repos/password", {"repo": repo, "password": self.repo_password}),
            "Overview",
        )
        self.wait_jobs_idle()
        print(f"ok stored password and snapshots for {repo}")

    def policy_fields(self, repo: str):
        return {
            "repo": repo,
            "keep_last": "3",
            "keep_within": "",
            "keep_hourly": "",
            "keep_daily": "7",
            "keep_weekly": "4",
            "keep_monthly": "12",
            "keep_yearly": "3",
            "tag_1": "pre-stop",
            "tag_1_last": "2",
            "tag_1_within": "",
            "tag_1_hourly": "",
            "tag_1_daily": "",
            "tag_1_weekly": "",
            "tag_1_monthly": "",
            "tag_1_yearly": "",
        }

    def run_check(self, repo: str):
        self.post(
            "/repos/maintenance",
            {"repo": repo, "job": "check", "subset_n": "", "subset_t": ""},
        )
        self.wait_jobs_idle()
        job = self.latest_job()
        if job["repo"] != repo or job["type"] != "check":
            raise RuntimeError(f"unexpected latest job: {job}")
        return job

    def seed_history(self):
        rows = self.rows(
            "SELECT path, usage_bytes, usage_files FROM repos "
            "WHERE missing = 0 AND usage_bytes IS NOT NULL ORDER BY path"
        )
        if not rows:
            raise RuntimeError("no measured repositories for history fixture")
        today = int(datetime.now(timezone.utc).timestamp() // 86400)
        stat = os.statvfs(self.work / "repos")
        total = stat.f_blocks * stat.f_frsize
        current_used = (stat.f_blocks - stat.f_bfree) * stat.f_frsize
        step = 2 * MIB
        with sqlite3.connect(self.db_path, timeout=30) as db:
            db.execute("PRAGMA busy_timeout=30000")
            with db:
                for path, usage_bytes, usage_files in rows:
                    repo_step = max(usage_bytes // 30, 64 * 1024)
                    for index in range(30):
                        value = max(1, usage_bytes - (29 - index) * repo_step)
                        db.execute(
                            "INSERT OR REPLACE INTO repo_history (repo, day, bytes) VALUES (?, ?, ?)",
                            (path, today - 29 + index, value),
                        )
                for index in range(30):
                    used = max(1, current_used - (29 - index) * step)
                    db.execute(
                        "INSERT OR REPLACE INTO volume_history (day, total, used, avail) VALUES (?, ?, ?, ?)",
                        (today - 29 + index, total, used, total - used),
                    )
        print("ok deterministic 30-day repository and volume history")

    def write_manifest(self, job_id: int):
        repository = "anna/website"
        shots = [
            {"name": "login", "path": "/login", "ready": "form[action=\"/login\"]", "text": "BelayPoint is sealed", "action": "login"},
            {"name": "overview", "path": "/", "ready": "table.overview", "text": "Needs attention"},
            {"name": "users", "path": "/users", "ready": "form[action=\"/users/add\"]", "text": "anna", "scroll": "footer"},
            {"name": "storage", "path": "/storage", "ready": "section.chart[aria-label=\"Volume per user\"]", "text": "Repositories by size"},
            {"name": "storage-trend", "path": "/storage", "ready": "section.chart[aria-label=\"Volume trend\"]", "text": "Growth per user", "scroll": "section.chart[aria-label=\"Volume trend\"]"},
            {"name": "repo-password", "path": "/repos/password?repo=anna/api", "ready": "input[name=\"password\"]", "text": "No password is stored yet"},
            {"name": "run-now", "path": f"/repos/view?repo={repository}&tab=run", "ready": "nav.tabs", "text": "Locks now:"},
            {"name": "retention", "path": f"/repos/view?repo={repository}&tab=retention", "ready": "form.stack.policy", "text": "all other snapshots", "action": "preview", "scroll": ".preview"},
            {"name": "schedule", "path": f"/repos/view?repo={repository}&tab=schedule", "ready": "form.stack.plan", "text": "Next run:"},
            {"name": "job-log", "path": f"/jobs/{job_id}/log", "ready": "pre.log", "text": "failed"},
            {"name": "settings", "path": "/settings", "ready": "input[name=\"event_failed\"]", "text": "Send test notification"},
        ]
        manifest = {
            "base_url": "https://belaypoint:8443",
            "out_dir": "/shots",
            "repository": repository,
            "password_repository": "anna/api",
            "job_id": job_id,
            "shots": shots,
        }
        with (self.work / "shots.json").open("w") as file:
            json.dump(manifest, file, indent=2)
            file.write("\n")

    def run(self):
        self.setup()
        self.add_users()
        names = self.seed_repositories()
        self.wait_for(lambda: self.scan_done_count() >= 1, "initial repository scan")
        self.rescan(names)
        for name in ("anna/website", "ben/mqtt", "chris/archive"):
            self.store_password(name)
        self.expect(self.post("/repos/owner-key", {"repo": "ben/legacy", "ownerkey": "yes"}), "owner")
        self.expect(self.post("/repos/archive", {"repo": "chris/archive", "archived": "yes"}), "archive")

        missing_parent = self.work / "missing"
        missing_parent.mkdir(exist_ok=True)
        (self.work / "repos" / "chris" / "missing").rename(missing_parent / "chris-missing")
        self.rescan(
            [name for name in names if name != "chris/missing"],
            ["chris/missing"],
        )
        print("ok archived, owner-kept and missing repository states")

        lock = self.work / "repos" / "anna" / "website" / "locks" / "demo-stale-lock"
        old = datetime.now(timezone.utc) - timedelta(hours=48)
        lock.write_text(json.dumps({"time": old.isoformat(), "pid": 999999}))
        os.utime(lock, (old.timestamp(), old.timestamp()))

        fields = self.policy_fields("anna/website")
        self.expect(self.post("/repos/policy", fields), "Retention")
        self.expect(self.post("/repos/forget-preview", fields), "Nothing has been changed.")
        self.expect(
            self.post(
                "/repos/plan",
                {
                    "repo": "anna/website",
                    "enabled": "yes",
                    "schedule": "0 3 * * *",
                    "unlock": "yes",
                    "forget": "yes",
                    "prune": "yes",
                    "check": "yes",
                    "check_subset_t": "7",
                },
            ),
            "Next run:",
        )
        print("ok retention preview and schedule")

        successful = self.run_check("ben/mqtt")
        if successful["state"] != "succeeded":
            raise RuntimeError(f"successful check fixture failed: {successful}")
        config = self.work / "repos" / "ben" / "mqtt" / "config"
        original = config.read_bytes()
        original_mode = stat.S_IMODE(config.stat().st_mode)
        config.chmod(original_mode | stat.S_IWUSR)
        try:
            config.write_bytes(b"not a restic config\n")
            failed = self.run_check("ben/mqtt")
            if failed["state"] != "failed":
                raise RuntimeError(f"failed check fixture unexpectedly: {failed}")
        finally:
            try:
                config.write_bytes(original)
            finally:
                config.chmod(original_mode)
        self.rescan([name for name in names if name != "chris/missing"], ["chris/missing"])
        print(f"ok real job logs: succeeded #{successful['id']}, failed #{failed['id']}")

        self.seed_history()
        self.post("/settings/notifications/test", {})
        self.wait_for(
            lambda: "test" in urlopen(
                f"http://127.0.0.1:{self.ntfy_port}/demo/json?poll=1", timeout=10
            ).read().decode().lower(),
            "ntfy test notification",
        )
        print("ok settings test notification")

        self.expect(self.post("/seal", {}), "Log in")
        self.write_manifest(failed["id"])
        print(f"ok sealed login state and shots.json (job-log #{failed['id']})")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--ntfy-port", type=int, required=True)
    parser.add_argument("--project", required=True)
    args = parser.parse_args()
    Demo(args.work, args.port, args.ntfy_port, args.project).run()


if __name__ == "__main__":
    main()
