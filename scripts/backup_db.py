"""Backup nocturno de la DB (B-11): pg_dump -Fc + manifiesto de conteos + retención.

Destino: BACKUP_DIR (def. /var/backups/urbi) y, si hay S3_BUCKET (R2), también al bucket
bajo `backups/`. Retención: BACKUP_RETENTION_DAYS (def. 14) local y en el bucket.
El manifiesto (`<dump>.json`) guarda conteos por tabla clave para que
`restore_drill.py` verifique que lo restaurado es lo que se respaldó.

Uso:  python3 scripts/run_job.py backup_db python3 scripts/backup_db.py
Env:  DATABASE_URL, BACKUP_DIR, BACKUP_RETENTION_DAYS, PG_DUMP (binario, def. pg_dump)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import psycopg2

# Tablas cuyo conteo se verifica al restaurar (las que no se pueden reconstruir).
TABLAS_CLAVE = [
    "usuarios", "agent", "intake", "visita_solicitud", "listing",
    "suscripciones_negocio", "admin_audit_log", "realtor_preferido_slot", "realtor_preferido_pago",
]


def _dsn() -> str:
    dsn = os.environ["DATABASE_URL"]
    return dsn.replace("postgresql+asyncpg://", "postgresql://")


def conteos(dsn: str, tablas=TABLAS_CLAVE) -> dict[str, int | None]:
    out: dict[str, int | None] = {}
    conn = psycopg2.connect(dsn)
    try:
        conn.autocommit = True
        cur = conn.cursor()
        for t in tablas:
            cur.execute("SELECT to_regclass(%s)", (f"public.{t}",))
            if cur.fetchone()[0] is None:
                out[t] = None
                continue
            cur.execute(f'SELECT count(*) FROM public."{t}"')
            out[t] = cur.fetchone()[0]
    finally:
        conn.close()
    return out


def _prune_local(d: Path, days: int) -> int:
    cutoff = time.time() - days * 86400
    n = 0
    for f in d.glob("urbi-*.dump*"):
        if f.stat().st_mtime < cutoff:
            f.unlink()
            n += 1
    return n


def _upload_s3(path: Path, days: int) -> str | None:
    bucket = os.getenv("S3_BUCKET") or os.getenv("AWS_BUCKET")
    if not bucket:
        return None
    import boto3
    c = boto3.client("s3", region_name=os.getenv("AWS_REGION") or "auto",
                     endpoint_url=(os.getenv("S3_ENDPOINT_URL") or os.getenv("AWS_ENDPOINT") or None))
    for suffix in ("", ".json"):
        c.upload_file(str(path) + suffix, bucket, f"backups/{path.name}{suffix}")
    cutoff = datetime.now(timezone.utc).timestamp() - days * 86400
    for page in c.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix="backups/urbi-"):
        for o in page.get("Contents", []):
            if o["LastModified"].timestamp() < cutoff:
                c.delete_object(Bucket=bucket, Key=o["Key"])
    return f"s3://{bucket}/backups/{path.name}"


def main() -> int:
    dsn = _dsn()
    d = Path(os.getenv("BACKUP_DIR", "/var/backups/urbi"))
    d.mkdir(parents=True, exist_ok=True)
    days = int(os.getenv("BACKUP_RETENTION_DAYS", "14"))
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    dump = d / f"urbi-{stamp}.dump"
    manifest = {"creado": stamp, "conteos": conteos(dsn)}
    with open(dump, "wb") as fh:
        p = subprocess.run([os.getenv("PG_DUMP", "pg_dump"), "-Fc", "--no-owner", dsn],
                           stdout=fh, stderr=subprocess.PIPE)
    if p.returncode != 0 or dump.stat().st_size == 0:
        dump.unlink(missing_ok=True)
        print(f"[backup_db] pg_dump falló: {p.stderr.decode()[-500:]}", file=sys.stderr)
        return 1
    manifest["bytes"] = dump.stat().st_size
    Path(str(dump) + ".json").write_text(json.dumps(manifest, indent=1))
    destino = _upload_s3(dump, days)
    podados = _prune_local(d, days)
    print(f"[backup_db] OK {dump.name} {manifest['bytes']} bytes; remoto={destino}; podados={podados}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
