#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_DB = Path.home() / ".codex" / "state_5.sqlite"
BACKUP_ROOT = Path.home() / ".codex" / "backups_state" / "provider-sync"


@dataclass
class ThreadRecord:
    thread_id: str
    rollout_path: Path | None
    model_provider: str


def now_seconds() -> int:
    return int(datetime.now(timezone.utc).timestamp())


def now_millis() -> int:
    return int(datetime.now(timezone.utc).timestamp() * 1000)


def load_threads(conn: sqlite3.Connection, thread_id: str | None, from_provider: str | None, target_provider: str) -> list[ThreadRecord]:
    conn.row_factory = sqlite3.Row
    cur = conn.cursor()
    params: list[object] = []
    where = []
    if thread_id:
        where.append("id = ?")
        params.append(thread_id)
    else:
        if from_provider:
            where.append("model_provider = ?")
            params.append(from_provider)
        else:
            where.append("model_provider <> ?")
            params.append(target_provider)

    sql = "SELECT id, rollout_path, model_provider FROM threads"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY updated_at DESC"

    records = []
    for row in cur.execute(sql, params):
        rollout_path = row["rollout_path"]
        records.append(
            ThreadRecord(
                thread_id=row["id"],
                rollout_path=Path(rollout_path) if rollout_path else None,
                model_provider=row["model_provider"],
            )
        )
    return records


def patch_rollout_file(path: Path, thread_id: str, target_provider: str, dry_run: bool) -> tuple[bool, str | None]:
    if not path.exists():
        return False, f"missing rollout file: {path}"

    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except UnicodeDecodeError:
        return False, f"non-utf8 rollout file: {path}"

    changed = False
    output_lines: list[str] = []
    for raw in lines:
        try:
            obj = json.loads(raw)
        except json.JSONDecodeError:
            output_lines.append(raw)
            continue

        payload = obj.get("payload")
        if (
            isinstance(obj, dict)
            and obj.get("type") == "session_meta"
            and isinstance(payload, dict)
            and payload.get("id") == thread_id
            and payload.get("model_provider") != target_provider
        ):
            payload["model_provider"] = target_provider
            changed = True
        output_lines.append(json.dumps(obj, ensure_ascii=False, separators=(",", ":")))

    if changed and not dry_run:
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text("\n".join(output_lines) + "\n", encoding="utf-8")
        shutil.move(str(tmp), str(path))

    return changed, None


def update_one(conn: sqlite3.Connection, record: ThreadRecord, target_provider: str, dry_run: bool) -> dict[str, object]:
    result = {
        "thread_id": record.thread_id,
        "old_provider": record.model_provider,
        "db_updated": False,
        "rollout_updated": False,
        "rollout_error": None,
    }

    if not dry_run:
        conn.execute(
            """
            UPDATE threads
            SET model_provider = ?, updated_at = ?, updated_at_ms = ?
            WHERE id = ?
            """,
            (target_provider, now_seconds(), now_millis(), record.thread_id),
        )
        result["db_updated"] = True

    if record.rollout_path is not None:
        changed, error = patch_rollout_file(record.rollout_path, record.thread_id, target_provider, dry_run)
        result["rollout_updated"] = changed
        result["rollout_error"] = error
    else:
        result["rollout_error"] = "missing rollout_path"

    return result


def collect_backup_dbs() -> list[Path]:
    if not BACKUP_ROOT.exists():
        return []
    return sorted(BACKUP_ROOT.glob("*/db/state_5.sqlite"))


def apply_backup_mirror(target_provider: str, thread_id: str | None, from_provider: str | None, dry_run: bool) -> list[dict[str, object]]:
    mirrored: list[dict[str, object]] = []
    for db_path in collect_backup_dbs():
        try:
            conn = sqlite3.connect(db_path)
            try:
                records = load_threads(conn, thread_id, from_provider, target_provider)
                conn.execute("BEGIN")
                for record in records:
                    conn.execute(
                        "UPDATE threads SET model_provider = ?, updated_at = ?, updated_at_ms = ? WHERE id = ?",
                        (target_provider, now_seconds(), now_millis(), record.thread_id),
                    )
                    mirrored.append({"backup_db": str(db_path), "thread_id": record.thread_id})
                if not dry_run:
                    conn.commit()
                else:
                    conn.rollback()
            finally:
                conn.close()
        except sqlite3.Error as exc:
            mirrored.append({"backup_db": str(db_path), "error": str(exc)})
    return mirrored


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync local Codex session provider metadata.")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="Path to state_5.sqlite")
    parser.add_argument("--provider", required=True, help="Target provider name")
    parser.add_argument("--thread-id", help="Limit to one thread id")
    parser.add_argument("--from-provider", help="Only update rows currently using this provider")
    parser.add_argument("--dry-run", action="store_true", help="Show what would change without writing")
    parser.add_argument("--mirror-backups", action="store_true", help="Also update provider-sync backup databases")
    args = parser.parse_args()

    if not args.db.exists():
        print(f"[ERROR] database not found: {args.db}")
        return 1

    conn = sqlite3.connect(str(args.db))
    try:
        records = load_threads(conn, args.thread_id, args.from_provider, args.provider)
        if not records:
            print("[OK] no matching threads found")
            return 0

        summary = {
            "matched": len(records),
            "updated_db": 0,
            "updated_rollout": 0,
            "missing_rollout": 0,
            "rollout_errors": 0,
        }

        conn.execute("BEGIN")
        for record in records:
            result = update_one(conn, record, args.provider, args.dry_run)
            if result["db_updated"]:
                summary["updated_db"] += 1
            if result["rollout_updated"]:
                summary["updated_rollout"] += 1
            if result["rollout_error"]:
                if str(result["rollout_error"]).startswith("missing rollout file") or result["rollout_error"] == "missing rollout_path":
                    summary["missing_rollout"] += 1
                else:
                    summary["rollout_errors"] += 1
                print(f"[WARN] {record.thread_id}: {result['rollout_error']}")
        if args.dry_run:
            conn.rollback()
        else:
            conn.commit()

        if args.mirror_backups:
            mirrored = apply_backup_mirror(args.provider, args.thread_id, args.from_provider, args.dry_run)
        else:
            mirrored = []

        print(json.dumps({**summary, "dry_run": args.dry_run, "mirrored": mirrored}, ensure_ascii=False, indent=2))
        return 0
    except sqlite3.Error as exc:
        conn.rollback()
        print(f"[ERROR] sqlite failure: {exc}")
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
