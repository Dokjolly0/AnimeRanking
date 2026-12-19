#!/usr/bin/env python3
"""Backup PostgreSQL cifrato con chiave separata (plan.md §18.4, ADR operativo).

Flusso:
1. ``pg_dump --format=custom`` con credenziali passate solo via variabili d'ambiente PG*;
2. cifratura del dump con ``age`` (destinatario pubblico) oppure ``gpg``;
3. manifest JSON con sha256, dimensione e metadati NON sensibili (niente password).

La chiave privata di decifratura non viene mai letta né salvata da questo script.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path

ENCRYPTION_CHOICES = ("age", "gpg", "none")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def pg_env_from_url(database_url: str, base_env: dict[str, str] | None = None) -> dict[str, str]:
    """Traduce l'URL PostgreSQL in variabili PG* per non esporre la password in argv."""
    parsed = urllib.parse.urlparse(database_url)
    if parsed.scheme not in ("postgres", "postgresql"):
        raise ValueError("DATABASE_URL non valido: schema atteso postgres/postgresql.")
    database = parsed.path.lstrip("/")
    if not parsed.hostname or not database:
        raise ValueError("DATABASE_URL deve contenere host e nome database.")
    env = dict(os.environ if base_env is None else base_env)
    env.update(
        {
            "PGHOST": parsed.hostname,
            "PGPORT": str(parsed.port or 5432),
            "PGUSER": urllib.parse.unquote(parsed.username or ""),
            "PGPASSWORD": urllib.parse.unquote(parsed.password or ""),
            "PGDATABASE": database,
        }
    )
    return env


def safe_database_info(database_url: str) -> dict:
    parsed = urllib.parse.urlparse(database_url)
    return {
        "host": parsed.hostname,
        "port": parsed.port or 5432,
        "name": parsed.path.lstrip("/"),
    }


def _ensure_binary(binary: str) -> str:
    resolved = shutil.which(binary)
    if not resolved:
        raise FileNotFoundError(f"Eseguibile richiesto non trovato nel PATH: {binary}")
    return resolved


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Backup PostgreSQL cifrato AnimeRank")
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL", ""))
    parser.add_argument(
        "--output-dir", default=os.environ.get("BACKUP_DIR", str(Path.cwd() / "backups"))
    )
    parser.add_argument(
        "--encryption",
        choices=ENCRYPTION_CHOICES,
        default=os.environ.get("BACKUP_ENCRYPTION", "age"),
    )
    parser.add_argument(
        "--recipient",
        default=os.environ.get("BACKUP_RECIPIENT", ""),
        help="Chiave pubblica age (age1...) o recipient gpg.",
    )
    parser.add_argument(
        "--allow-plaintext",
        action="store_true",
        help="Consente esplicitamente un backup non cifrato (solo sviluppo/test).",
    )
    parser.add_argument("--pg-dump", default=os.environ.get("PG_DUMP", "pg_dump"))
    parser.add_argument("--age-binary", default=os.environ.get("AGE_BINARY", "age"))
    parser.add_argument("--gpg-binary", default=os.environ.get("GPG_BINARY", "gpg"))
    parser.add_argument("--timestamp", default=None, help="Timestamp fisso per test (YYYYMMDDTHHMMSSZ).")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    database_url = (args.database_url or "").strip()
    if not database_url:
        parser.error("Specificare --database-url oppure impostare DATABASE_URL.")
    if args.encryption == "none" and not args.allow_plaintext:
        parser.error("Backup non cifrato richiesto: usare --encryption age|gpg oppure --allow-plaintext.")
    recipient = (args.recipient or "").strip()
    if args.encryption != "none" and not recipient:
        parser.error("Specificare --recipient (chiave pubblica age o recipient gpg) per cifrare il backup.")

    try:
        pg_env = pg_env_from_url(database_url)
    except ValueError as exc:
        parser.error(str(exc))

    stamp = args.timestamp or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    encrypted = args.encryption != "none"
    suffix = ".dump.age" if args.encryption == "age" else ".dump.gpg" if args.encryption == "gpg" else ".dump"
    final_path = output_dir / f"animerank-{stamp}{suffix}"
    manifest_path = output_dir / f"animerank-{stamp}{suffix}.manifest.json"

    try:
        pg_dump_bin = _ensure_binary(args.pg_dump)
        age_bin = _ensure_binary(args.age_binary) if args.encryption == "age" else None
        gpg_bin = _ensure_binary(args.gpg_binary) if args.encryption == "gpg" else None

        with tempfile.TemporaryDirectory(prefix="animerank-backup-") as temp_dir:
            raw_dump = Path(temp_dir) / f"animerank-{stamp}.dump"
            subprocess.run(
                [
                    pg_dump_bin,
                    "--format=custom",
                    "--no-owner",
                    "--no-privileges",
                    "--file",
                    str(raw_dump),
                ],
                env=pg_env,
                check=True,
                capture_output=True,
                text=True,
            )
            if not raw_dump.is_file() or raw_dump.stat().st_size == 0:
                raise RuntimeError("pg_dump non ha prodotto un dump valido.")

            if args.encryption == "none":
                shutil.move(str(raw_dump), str(final_path))
            elif args.encryption == "age":
                subprocess.run(
                    [age_bin, "-r", recipient, "-o", str(final_path), str(raw_dump)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            else:
                subprocess.run(
                    [
                        gpg_bin,
                        "--batch",
                        "--yes",
                        "--trust-model",
                        "always",
                        "--encrypt",
                        "--recipient",
                        recipient,
                        "--output",
                        str(final_path),
                        str(raw_dump),
                    ],
                    check=True,
                    capture_output=True,
                    text=True,
                )
            if not final_path.is_file() or final_path.stat().st_size == 0:
                raise RuntimeError("Cifratura del backup non riuscita: file di output assente o vuoto.")

        manifest = {
            "schemaVersion": 1,
            "createdAt": datetime.now(timezone.utc).isoformat(),
            "filename": final_path.name,
            "encrypted": encrypted,
            "encryption": args.encryption,
            "sha256": sha256_file(final_path),
            "sizeBytes": final_path.stat().st_size,
            "format": "pg_dump-custom",
            "database": safe_database_info(database_url),
        }
        manifest_path.write_text(
            json.dumps(manifest, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(json.dumps({"backup": str(final_path), "manifest": str(manifest_path)}))
        return 0
    except (OSError, subprocess.CalledProcessError, RuntimeError, ValueError) as exc:
        if final_path.exists():
            try:
                final_path.unlink()
            except OSError:
                pass
        print(f"Backup non riuscito: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
