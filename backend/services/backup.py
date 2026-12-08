"""后台数据库备份服务（G11-B6）。

复用 scripts/backup_db.py 的 SQLite 在线一致性备份（WAL checkpoint + Connection.backup），
提供 create/list/download/verify。恢复走 db_config.apply_config 的既有链路（本服务
只做「备份前预检 + 恢复前强制自动备份」，真正的切换由 db_config 完成）。

注意：备份目录必须在 BASE_DIR 下（防路径穿越）；下载只接受清单里的文件名。
"""

from __future__ import annotations

import gzip
import os
import sqlite3
from typing import Any

from fastapi import HTTPException

from db.database import BASE_DIR

BACKUP_DIR = os.path.join(BASE_DIR, "backups")
PREFIX = "xuefeng-"


def _ensure_dir() -> None:
    os.makedirs(BACKUP_DIR, exist_ok=True)


def _safe_path(name: str) -> str:
    """只允许清单内的备份文件名，防目录穿越。"""
    if not name or "/" in name or "\\" in name or ".." in name:
        raise HTTPException(status_code=400, detail="非法备份文件名")
    if not name.startswith(PREFIX) or not name.endswith((".db", ".db.gz")):
        raise HTTPException(status_code=400, detail="非法备份文件名")
    path = os.path.join(BACKUP_DIR, name)
    if not os.path.isfile(path):
        raise HTTPException(status_code=404, detail="备份不存在")
    return path


def create(keep: int = 7, compress: bool = False) -> dict[str, Any]:
    from scripts.backup_db import backup

    _ensure_dir()
    result = backup(BACKUP_DIR, keep=max(1, min(keep, 30)), compress=compress)
    return result


def list_backups() -> dict[str, Any]:
    _ensure_dir()
    rows = []
    for name in sorted(os.listdir(BACKUP_DIR), reverse=True):
        if not name.startswith(PREFIX) or not name.endswith((".db", ".db.gz")):
            continue
        path = os.path.join(BACKUP_DIR, name)
        rows.append({"name": name, "size": os.path.getsize(path)})
    return {"ok": True, "rows": rows}


def verify(name: str) -> dict[str, Any]:
    path = _safe_path(name)
    try:
        if path.endswith(".gz"):
            # 解压到临时文件再验，避免污染备份目录
            import tempfile

            with gzip.open(path, "rb") as f, tempfile.NamedTemporaryFile(suffix=".db") as tmp:
                while True:
                    chunk = f.read(1 << 20)
                    if not chunk:
                        break
                    tmp.write(chunk)
                tmp.flush()
                con = sqlite3.connect(tmp.name)
                check = con.execute("PRAGMA quick_check").fetchone()
                con.close()
        else:
            con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
            check = con.execute("PRAGMA quick_check").fetchone()
            con.close()
        ok = bool(check and check[0] == "ok")
        return {"ok": ok, "name": name, "result": check[0] if check else "unknown"}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "name": name, "error": str(exc)}


def download_path(name: str) -> str:
    return _safe_path(name)
