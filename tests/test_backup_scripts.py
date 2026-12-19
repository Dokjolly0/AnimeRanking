"""Test unitari (con subprocess mockati) per scripts/backup/*.

Non richiedono Docker né PostgreSQL: verificano argomenti, gestione chiavi,
creazione manifest/report, rifiuto di backup in chiaro non confermati e
protezione del database target di restore-check.
"""

from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts" / "backup"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import backup_postgres  # noqa: E402
import restore_check  # noqa: E402

DATABASE_URL = "postgresql://animerank:SuperSecret123@db.example:5432/animerank"
TARGET_URL = "postgresql://animerank:TargetSecret456@localhost:5432/animerank_restore_check"


def fake_completed(stdout: str = "") -> SimpleNamespace:
    return SimpleNamespace(returncode=0, stdout=stdout, stderr="")


class BackupPostgresTests(unittest.TestCase):
    def test_pg_env_does_not_expose_password_in_safe_metadata(self) -> None:
        env = backup_postgres.pg_env_from_url(DATABASE_URL)
        self.assertEqual(env["PGHOST"], "db.example")
        self.assertEqual(env["PGPORT"], "5432")
        self.assertEqual(env["PGUSER"], "animerank")
        self.assertEqual(env["PGPASSWORD"], "SuperSecret123")
        self.assertEqual(env["PGDATABASE"], "animerank")
        info = backup_postgres.safe_database_info(DATABASE_URL)
        self.assertEqual(info, {"host": "db.example", "port": 5432, "name": "animerank"})
        self.assertNotIn("SuperSecret123", json.dumps(info))
        with self.assertRaises(ValueError):
            backup_postgres.pg_env_from_url("mysql://user:pass@host/db")

    def test_age_encrypted_backup_writes_dump_and_manifest_without_secrets(self) -> None:
        calls: list[tuple[list[str], dict]] = []

        def fake_run(cmd, **kwargs):
            calls.append((list(cmd), kwargs))
            if cmd[0].endswith("pg_dump"):
                output = Path(cmd[cmd.index("--file") + 1])
                output.write_bytes(b"PGDMP-RAW-DUMP")
            elif cmd[0].endswith("age"):
                output = Path(cmd[cmd.index("-o") + 1])
                output.write_bytes(b"AGE-ENCRYPTED-BYTES")
            return fake_completed()

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            backup_postgres.shutil, "which", side_effect=lambda name: name
        ), patch.object(backup_postgres.subprocess, "run", side_effect=fake_run):
            code = backup_postgres.main(
                [
                    "--database-url",
                    DATABASE_URL,
                    "--output-dir",
                    tmp,
                    "--encryption",
                    "age",
                    "--recipient",
                    "age1testpublickey",
                    "--timestamp",
                    "20261219T120000Z",
                ]
            )
            self.assertEqual(code, 0)
            backup_file = Path(tmp) / "animerank-20261219T120000Z.dump.age"
            self.assertTrue(backup_file.is_file())
            self.assertEqual(backup_file.read_bytes(), b"AGE-ENCRYPTED-BYTES")
            manifest_path = Path(tmp) / "animerank-20261219T120000Z.dump.age.manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(manifest["schemaVersion"], 1)
            self.assertEqual(manifest["filename"], backup_file.name)
            self.assertTrue(manifest["encrypted"])
            self.assertEqual(manifest["encryption"], "age")
            self.assertEqual(manifest["database"]["host"], "db.example")
            self.assertEqual(manifest["database"]["name"], "animerank")
            self.assertEqual(manifest["sha256"], hashlib.sha256(b"AGE-ENCRYPTED-BYTES").hexdigest())
            self.assertEqual(manifest["sizeBytes"], len(b"AGE-ENCRYPTED-BYTES"))
            self.assertNotIn("SuperSecret123", manifest_path.read_text(encoding="utf-8"))

        # La password non compare mai negli argomenti dei processi; pg_dump la riceve via env.
        all_args = " ".join(" ".join(cmd) for cmd, _ in calls)
        self.assertNotIn("SuperSecret123", all_args)
        self.assertNotIn("postgresql://", all_args)
        pg_dump_call = next((cmd, kw) for cmd, kw in calls if cmd[0].endswith("pg_dump"))
        self.assertEqual(pg_dump_call[1]["env"]["PGPASSWORD"], "SuperSecret123")
        self.assertIn("--format=custom", pg_dump_call[0])
        age_call = next(cmd for cmd, _ in calls if cmd[0].endswith("age"))
        self.assertEqual(age_call[1:4], ["-r", "age1testpublickey", "-o"])

    def test_plaintext_backup_requires_explicit_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, patch.object(
            backup_postgres.shutil, "which", side_effect=lambda name: name
        ):
            with self.assertRaises(SystemExit):
                backup_postgres.main(
                    [
                        "--database-url",
                        DATABASE_URL,
                        "--output-dir",
                        tmp,
                        "--encryption",
                        "none",
                    ]
                )
            self.assertEqual(list(Path(tmp).iterdir()), [])

    def test_plaintext_backup_allowed_for_dev_copy(self) -> None:
        def fake_run(cmd, **kwargs):
            if cmd[0].endswith("pg_dump"):
                Path(cmd[cmd.index("--file") + 1]).write_bytes(b"PLAIN-DUMP")
            return fake_completed()

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            backup_postgres.shutil, "which", side_effect=lambda name: name
        ), patch.object(backup_postgres.subprocess, "run", side_effect=fake_run):
            code = backup_postgres.main(
                [
                    "--database-url",
                    DATABASE_URL,
                    "--output-dir",
                    tmp,
                    "--encryption",
                    "none",
                    "--allow-plaintext",
                    "--timestamp",
                    "20261219T120001Z",
                ]
            )
            self.assertEqual(code, 0)
            manifest = json.loads(
                (Path(tmp) / "animerank-20261219T120001Z.dump.manifest.json").read_text(
                    encoding="utf-8"
                )
            )
            self.assertFalse(manifest["encrypted"])
            self.assertEqual(manifest["encryption"], "none")

    def test_backup_failure_returns_non_zero_and_leaves_no_partial_file(self) -> None:
        def fake_run(cmd, **kwargs):
            if cmd[0].endswith("pg_dump"):
                raise backup_postgres.subprocess.CalledProcessError(1, cmd)
            return fake_completed()

        with tempfile.TemporaryDirectory() as tmp, patch.object(
            backup_postgres.shutil, "which", side_effect=lambda name: name
        ), patch.object(backup_postgres.subprocess, "run", side_effect=fake_run):
            code = backup_postgres.main(
                [
                    "--database-url",
                    DATABASE_URL,
                    "--output-dir",
                    tmp,
                    "--encryption",
                    "age",
                    "--recipient",
                    "age1test",
                    "--timestamp",
                    "20261219T120002Z",
                ]
            )
            self.assertEqual(code, 1)
            self.assertEqual(list(Path(tmp).iterdir()), [])


class RestoreCheckTests(unittest.TestCase):
    @staticmethod
    def _psql_stdout(sql: str) -> str:
        mapping = {
            "SELECT count(*) FROM users;": "2",
            "SELECT count(*) FROM anime;": "3",
            "SELECT count(*) FROM user_anime;": "4",
            "SELECT count(*) FROM anime_titles;": "5",
        }
        return mapping.get(sql, "0")

    def test_restore_check_success_on_isolated_db_writes_report(self) -> None:
        calls: list[tuple[list[str], dict]] = []

        def fake_run(cmd, **kwargs):
            calls.append((list(cmd), kwargs))
            if cmd[0].endswith("age"):
                Path(cmd[cmd.index("-o") + 1]).write_bytes(b"PGDMP-RAW")
                return fake_completed()
            if cmd[0].endswith("pg_restore"):
                return fake_completed()
            if cmd[0].endswith("psql"):
                return fake_completed(self._psql_stdout(cmd[-1]))
            return fake_completed()

        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp) / "backup.dump.age"
            backup.write_bytes(b"ENCRYPTED")
            report_path = Path(tmp) / "report.json"
            with patch.object(
                restore_check.shutil, "which", side_effect=lambda name: name
            ), patch.object(restore_check.subprocess, "run", side_effect=fake_run):
                code = restore_check.main(
                    [
                        "--backup",
                        str(backup),
                        "--target-database-url",
                        TARGET_URL,
                        "--encryption",
                        "age",
                        "--identity-file",
                        str(Path(tmp) / "identity.txt"),
                        "--report",
                        str(report_path),
                    ]
                )
            self.assertEqual(code, 0)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "ok")
            self.assertEqual(
                report["counts"], {"users": 2, "anime": 3, "user_anime": 4, "anime_titles": 5}
            )
            self.assertTrue(all(check["ok"] for check in report["checks"]))
            self.assertEqual(report["target"]["name"], "animerank_restore_check")
            report_text = report_path.read_text(encoding="utf-8")
            self.assertNotIn("TargetSecret456", report_text)
            all_args = " ".join(" ".join(cmd) for cmd, _ in calls)
            self.assertNotIn("TargetSecret456", all_args)
            restore_call = next((cmd, kw) for cmd, kw in calls if cmd[0].endswith("pg_restore"))
            self.assertEqual(restore_call[1]["env"]["PGPASSWORD"], "TargetSecret456")
            self.assertIn("--exit-on-error", restore_call[0])

    def test_restore_check_detects_integrity_failure(self) -> None:
        def fake_run(cmd, **kwargs):
            if cmd[0].endswith("psql"):
                sql = cmd[-1]
                if "orphan" in sql or "LEFT JOIN users" in sql:
                    return fake_completed("1")
                return fake_completed(self._psql_stdout(sql))
            return fake_completed()

        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp) / "backup.dump"
            backup.write_bytes(b"PLAIN")
            report_path = Path(tmp) / "report.json"
            with patch.object(
                restore_check.shutil, "which", side_effect=lambda name: name
            ), patch.object(restore_check.subprocess, "run", side_effect=fake_run):
                code = restore_check.main(
                    [
                        "--backup",
                        str(backup),
                        "--target-database-url",
                        TARGET_URL,
                        "--encryption",
                        "none",
                        "--report",
                        str(report_path),
                    ]
                )
            self.assertEqual(code, 1)
            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(report["status"], "failed")
            failed = [check for check in report["checks"] if not check["ok"]]
            self.assertEqual(len(failed), 1)
            self.assertEqual(failed[0]["name"], "user_anime_orphan_user")

    def test_restore_check_refuses_non_isolated_target_without_explicit_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            backup = Path(tmp) / "backup.dump"
            backup.write_bytes(b"PLAIN")
            with self.assertRaises(SystemExit):
                restore_check.main(
                    [
                        "--backup",
                        str(backup),
                        "--target-database-url",
                        "postgresql://animerank:pass@localhost:5432/animerank",
                        "--encryption",
                        "none",
                    ]
                )


if __name__ == "__main__":
    unittest.main()
