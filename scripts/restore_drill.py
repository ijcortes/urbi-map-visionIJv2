"""Simulacro de restauración (B-11): restaura el último dump en una DB temporal y
compara los conteos contra el manifiesto escrito por backup_db.py. Sale 1 si algo
no coincide → run_job lo alerta. Un backup que nunca se restauró no es un backup.

Uso:  python3 scripts/run_job.py restore_drill python3 scripts/restore_drill.py
Env:  DATABASE_URL (servidor; el usuario necesita CREATEDB), BACKUP_DIR, PG_RESTORE,
      DRILL_DUMP (ruta explícita; si no, el más reciente de BACKUP_DIR)
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg2

sys.path.insert(0, str(Path(__file__).parent))
from backup_db import conteos  # noqa: E402


def _con_db(dsn: str, db: str) -> str:
    u = urlsplit(dsn)
    return urlunsplit((u.scheme, u.netloc, "/" + db, u.query, u.fragment))


def main() -> int:
    dsn = os.environ["DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    explicit = os.getenv("DRILL_DUMP")
    if explicit:
        dump = Path(explicit)
    else:
        d = Path(os.getenv("BACKUP_DIR", "/var/backups/urbi"))
        dumps = sorted(d.glob("urbi-*.dump"))
        if not dumps:
            print("[restore_drill] no hay dumps en BACKUP_DIR", file=sys.stderr)
            return 1
        dump = dumps[-1]
    manifest = json.loads(Path(str(dump) + ".json").read_text())
    tmp = f"urbi_drill_{int(time.time())}"
    admin = psycopg2.connect(_con_db(dsn, "postgres"))
    admin.autocommit = True
    try:
        admin.cursor().execute(f'CREATE DATABASE "{tmp}"')
        tdsn = _con_db(dsn, tmp)
        c = psycopg2.connect(tdsn)
        c.autocommit = True
        for ext in ("postgis", "pg_trgm", "unaccent"):
            try:
                c.cursor().execute(f'CREATE EXTENSION IF NOT EXISTS "{ext}"')
            except Exception:
                pass
        c.close()
        with open(dump, "rb") as fh:
            p = subprocess.run([os.getenv("PG_RESTORE", "pg_restore"), "--no-owner", "-d", tdsn],
                               stdin=fh, stderr=subprocess.PIPE)
        # pg_restore devuelve !=0 por avisos benignos (extensiones); lo que decide es el conteo.
        got = conteos(tdsn, list(manifest["conteos"]))
        malos = {t: (manifest["conteos"][t], got.get(t)) for t in manifest["conteos"]
                 if manifest["conteos"][t] != got.get(t)}
        if malos:
            print(f"[restore_drill] FALLÓ {dump.name}: esperado vs restaurado {malos}\n"
                  f"{p.stderr.decode()[-400:]}", file=sys.stderr)
            return 1
        print(f"[restore_drill] OK {dump.name}: {got}")
        return 0
    finally:
        try:
            admin.cursor().execute(f'DROP DATABASE IF EXISTS "{tmp}" WITH (FORCE)')
        finally:
            admin.close()


if __name__ == "__main__":
    sys.exit(main())
