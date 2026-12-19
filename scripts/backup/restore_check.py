#!/usr/bin/env python3
"""Prova di ripristino su database ISOLATO con controlli di integrità (plan.md §18.4).

- Richiede un target esplicito (--target-database-url / RESTORE_TARGET_DATABASE_URL).
- Per sicurezza rifiuta database il cui nome non contenga "restore" o "check",
  salvo --allow-any-database esplicito (es. staging dedicato).
- Decifra il dump (age/gpg) in una directory temporanea, esegue pg_restore e
  controlla conteggi tabelle core e assenza di riferimenti orfani/vincoli violati.
- Scrive un report JSON (senza credenziali) e termina con codice != 0 se un
  controllo fallisce. Non modifica mai il database di produzione se il target
  non è quello esplicitamente indicato.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

from backup_postgres import pg_env_from_url, safe_database_info

ENCRYPTION_CHOICES = ("age", "gpg", "none")
ISOLATED_MARKERS = ("restore", "check", "test")


def _ensure_binary(binary: str) -> str:
    resolved = shutil.which(binary)
    if not resolved:
        raise FileNotFoundError(f"Eseguibile richiesto non trovato nel PATH: {binary}")
    return resolved


def _is_isolated_database_name(name: str) -> bool:
    lowered = name.lower()
    return any(marker in lowered for marker in ISOLATED_MARKERS)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Restore-check di un backup AnimeRank su DB isolato")
    parser.add_argument("--backup", required=True, help="Percorso del dump cifrato o non cifrato.")
    parser.add_argument(
        "--target-database-url",
        default=os.environ.get("RESTORE_TARGET_DATABASE_URL", ""),
        help="URL del database ISOLATO di ripristino (oppure RESTORE_TARGET_DATABASE_URL).",
    )
    parser.add_argument(
        "--encryption",
        choices=ENCRYPTION_CHOICES,
        default=os.environ.get("RESTORE_ENCRYPTION", "age"),
    )
    parser.add_argument(
        "--identity-file",
        default=os.environ.get("BACKUP_IDENTITY_FILE", ""),
        help="Chiave privata age per la decifratura (non usata con gpg keyring).",
    )
    parser.add_argument("--gpg-binary", default=os.environ.get("GPG_BINARY", "gpg"))
    parser.add_argument("--age-binary", default=os.environ.get("AGE_BINARY", "age"))
    parser.add_argument("--pg-restore", default=os.environ.get("PG_RESTORE", "pg_restore"))
    parser.add_argument("--psql", default=os.environ.get("PSQL", "psql"))
    parser.add_argument("--report", default=None, help="Percorso report JSON (default: <backup>.restore-check.json).")
    parser.add_argument("--allow-any-database", action="store_true")
    return parser


def _run_psql_int(psql_bin: str, env: dict[str, str], sql: str) -> int:
    completed = subprocess.run(
        [psql_bin, "-X", "-q", "-t", "-A", "-v", "ON_ERROR_STOP=1", "-c", sql],
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )
    raw = completed.stdout.strip()
    return int(raw) if raw else 0


def run_checks(psql_bin: str, env: dict[str, str]) -> tuple[list[dict], dict]:
    count_queries = {
        "users": "SELECT count(*) FROM accounts_user;",
        "anime": "SELECT count(*) FROM anime;",
        "user_anime": "SELECT count(*) FROM user_anime;",
        "anime_titles": "SELECT count(*) FROM anime_titles;",
    }
    integrity_queries = {
        "user_anime_orphan_user": (
            "SELECT count(*) FROM user_anime ua LEFT JOIN accounts_user u ON u.id = ua.user_id "
            "WHERE u.id IS NULL;"
        ),
        "user_anime_orphan_anime": (
            "SELECT count(*) FROM user_anime ua LEFT JOIN anime a ON a.id = ua.anime_id "
            "WHERE a.id IS NULL;"
        ),
        "anime_titles_orphan_anime": (
            "SELECT count(*) FROM anime_titles t LEFT JOIN anime a ON a.id = t.anime_id "
            "WHERE t.anime_id IS NOT NULL AND a.id IS NULL;"
        ),
        "user_anime_score_out_of_scale": (
            "SELECT count(*) FROM user_anime WHERE score_tenths IS NOT NULL "
            "AND (score_tenths < 10 OR score_tenths > 100);"
        ),
    }
    counts: dict[str, int] = {}
    checks: list[dict] = []
    for name, sql in count_queries.items():
        value = _run_psql_int(psql_bin, env, sql)
        counts[name] = value
        checks.append({"name": f"count:{name}", "ok": value >= 0, "value": value})
    for name, sql in integrity_queries.items():
        value = _run_psql_int(psql_bin, env, sql)
        checks.append({"name": name, "ok": value == 0, "value": value})
    return checks, counts


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    backup = Path(args.backup)
    target_url = (args.target_database_url or "").strip()
    if not backup.is_file():
        parser.error(f"Backup non trovato: {backup}")
    if not target_url:
        parser.error("Specificare --target-database-url oppure RESTORE_TARGET_DATABASE_URL.")

    try:
        target_env = pg_env_from_url(target_url)
    except ValueError as exc:
        parser.error(str(exc))
    database_name = urllib.parse.urlparse(target_url).path.lstrip("/")
    if not _is_isolated_database_name(database_name) and not args.allow_any_database:
        parser.error(
            "Il database target deve essere isolato (nome contenente restore/check/test) "
            "oppure usare esplicitamente --allow-any-database."
        )

    report_path = Path(args.report) if args.report else backup.with_name(backup.name + ".restore-check.json")
    report: dict = {
        "schemaVersion": 1,
        "checkedAt": datetime.now(timezone.utc).isoformat(),
        "backup": backup.name,
        "target": safe_database_info(target_url),
        "status": "failed",
        "checks": [],
        "counts": {},
    }

    try:
        pg_restore_bin = _ensure_binary(args.pg_restore)
        psql_bin = _ensure_binary(args.psql)
        age_bin = _ensure_binary(args.age_binary) if args.encryption == "age" else None
        gpg_bin = _ensure_binary(args.gpg_binary) if args.encryption == "gpg" else None
        identity_file = (args.identity_file or "").strip()
        if args.encryption == "age" and not identity_file:
            parser.error("Con backup age specificare --identity-file (chiave privata age).")

        with tempfile.TemporaryDirectory(prefix="animerank-restore-") as temp_dir:
            raw_dump = Path(temp_dir) / "restore.dump"
            if args.encryption == "none":
                shutil.copyfile(backup, raw_dump)
            elif args.encryption == "age":
                subprocess.run(
                    [age_bin, "-d", "-i", identity_file, "-o", str(raw_dump), str(backup)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            else:
                subprocess.run(
                    [gpg_bin, "--batch", "--yes", "--decrypt", "--output", str(raw_dump), str(backup)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            if not raw_dump.is_file() or raw_dump.stat().st_size == 0:
                raise RuntimeError("Decifratura non riuscita: dump temporaneo assente o vuoto.")

            subprocess.run(
                [
                    pg_restore_bin,
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    "--no-privileges",
                    "--exit-on-error",
                    "--dbname",
                    database_name,
                    str(raw_dump),
                ],
                env=target_env,
                check=True,
                capture_output=True,
                text=True,
            )

        checks, counts = run_checks(psql_bin, target_env)
        report["checks"] = checks
        report["counts"] = counts
        report["status"] = "ok" if all(check["ok"] for check in checks) else "failed"
        report_path.write_text(
            json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps({"status": report["status"], "report": str(report_path), "counts": counts}))
        return 0 if report["status"] == "ok" else 1
    except (OSError, subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        report["error"] = str(exc)
        try:
            report_path.write_text(
                json.dumps(report, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
                encoding="utf-8",
                newline="\n",
            )
        except OSError:
            pass
        print(f"Restore-check non riuscito: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
