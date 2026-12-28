"""Back up PostgreSQL, simulate data loss, restore it and prove the data is back."""

import json
import secrets
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

NS = "atlas-data"
FILES = Path("deploy/database")
CHECKSUM = "SELECT count(*) || ':' || md5(string_agg(id || name, ',' ORDER BY id)) FROM recovery_test"


def run(*command, stdin=None, check=True):
    result = subprocess.run(command, capture_output=True, text=True, input=stdin)
    if check and result.returncode != 0:
        raise RuntimeError(f"{' '.join(command[:4])}: {result.stderr.strip()[-600:]}")
    return result.stdout.strip()


def kubectl(*args, **options):
    return run("kubectl", "-n", NS, *args, **options)


def sql(query):
    return kubectl("exec", "postgres-0", "--", "psql", "-U", "atlas", "-qtAc", query)


def wait_for_job(name):
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        status = json.loads(kubectl("get", "job", name, "-o", "json")).get("status", {})
        if status.get("succeeded"):
            return kubectl("logs", f"job/{name}")
        if any(c["type"] == "Failed" for c in status.get("conditions", [])):
            break
        time.sleep(2)
    raise RuntimeError(f"{name} failed: {kubectl('logs', f'job/{name}', check=False)[-600:]}")


def deploy():
    run("kubectl", "apply", "-f", str(FILES / "postgres.yaml"))
    if not kubectl("get", "secret", "postgres", "--ignore-not-found", "-o", "name"):
        secret = {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": "postgres", "namespace": NS},
            "stringData": {"password": secrets.token_urlsafe(32)},
        }
        run("kubectl", "create", "-f", "-", stdin=json.dumps(secret))
    kubectl("rollout", "status", "statefulset/postgres", "--timeout=300s")


def main():
    deploy()
    print("[PASS] PostgreSQL is running", flush=True)

    sql("DROP TABLE IF EXISTS recovery_test")
    sql("CREATE TABLE recovery_test (id int PRIMARY KEY, name text)")
    sql("INSERT INTO recovery_test SELECT i, 'order-' || i FROM generate_series(1, 1000) i")
    before = sql(CHECKSUM)

    kubectl("delete", "job", "backup-test", "postgres-restore", "--ignore-not-found")
    kubectl("create", "job", "backup-test", "--from=cronjob/postgres-backup")
    backup = wait_for_job("backup-test")
    print(f"[PASS] {backup}", flush=True)

    sql("DROP TABLE recovery_test")
    lost = sql("SELECT to_regclass('recovery_test') IS NULL") == "t"
    print(f"[{'PASS' if lost else 'FAIL'}] data loss simulated", flush=True)

    start = time.monotonic()
    kubectl("apply", "-f", str(FILES / "restore-job.yaml"))
    restore = wait_for_job("postgres-restore")
    seconds = round(time.monotonic() - start, 1)
    after = sql(CHECKSUM)
    print(f"[PASS] {restore} in {seconds}s", flush=True)

    ok = lost and before == after and before.startswith("1000:")
    print(f"[{'PASS' if ok else 'FAIL'}] before {before} / after {after}")
    sql("DROP TABLE recovery_test")
    kubectl("delete", "job", "backup-test", "postgres-restore")

    record = {
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "backup": backup,
        "restore": restore,
        "restore_seconds": seconds,
        "checksum_before": before,
        "checksum_after": after,
        "result": "PASS" if ok else "FAIL",
    }
    with Path("evidence/backup-restore.jsonl").open("a", newline="\n") as file:
        file.write(json.dumps(record) + "\n")
    print("RESULT:", record["result"])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as error:
        print(f"[FAIL] {error}\nRESULT: FAIL")
        sys.exit(1)
