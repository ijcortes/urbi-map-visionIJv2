"""G5 — operación: crontab válido, timeout de jobs, backup/restore con conteos."""
import re
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _cron_lines():
    txt = (ROOT / "Dockerfile.cron").read_text()
    return [m for m in re.findall(r'^\s*"([^"]+ app cd /app [^"]+)"', txt, re.M)]


def test_crontab_cada_job_apunta_a_un_script_existente_y_nombres_unicos():
    lines = _cron_lines()
    assert len(lines) >= 25
    nombres = []
    for ln in lines:
        m = re.search(r"run_job\.py (\S+) ", ln)
        assert m, f"línea sin run_job: {ln}"
        nombres.append(m.group(1))
        # campos de cron: 5 + usuario
        assert len(ln.split()) > 7
        for sc in re.findall(r"(?:python3 (?:-m )?)((?:scripts|scraping)/[\w./]+\.py)", ln):
            assert (ROOT / sc).exists(), f"{sc} no existe ({ln[:60]})"
    # 'ingest_pois' encadena varios run_job en una línea (a propósito, B-12)
    primeros = [re.search(r"run_job\.py (\S+) ", ln).group(1) for ln in lines]
    assert len(primeros) == len(set(primeros)), "nombre de job duplicado"
    assert "backup_db" in primeros and "restore_drill" in primeros


def test_run_job_mata_job_colgado_y_devuelve_124(monkeypatch):
    sys.path.insert(0, str(ROOT / "scripts"))
    import run_job
    monkeypatch.setenv("JOB_TIMEOUT_S", "1")
    monkeypatch.setattr(run_job, "_ledger_start", lambda j: None)
    fin = {}
    monkeypatch.setattr(run_job, "_ledger_finish", lambda rid, code, dur, tail: fin.update(code=code, tail=tail))
    alertas = []
    monkeypatch.setattr(run_job, "_notify", lambda s, b: alertas.append(s))
    t0 = time.time()
    code = run_job.run("g5_timeout_test", [sys.executable, "-c", "import time; time.sleep(30)"])
    assert code == 124 and time.time() - t0 < 10
    assert fin["code"] == 124 and "TIMEOUT" in fin["tail"] and alertas
