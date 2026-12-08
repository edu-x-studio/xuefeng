#!/usr/bin/env python3
"""导出当前 ORM 模型的目标 schema 快照（G10）。

用途：``tests/test_schema_parity.py`` 以快照为「生产库应有的形态」基准。
一旦改动模型（加列/改类型/加索引），必须：
  1. 同步写一条 ``db/migrations/m0xx_*.py``；
  2. 重跑本脚本更新快照；
三步齐了才算一次合法的 schema 变更。

用法：python scripts/dump_schema.py
"""

from __future__ import annotations

import json
import pathlib
import sys
import tempfile

from sqlalchemy import create_engine

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from db import models  # noqa: E402,F401  注册模型
from db.database import Base  # noqa: E402
from tests.schema_snapshot import describe  # noqa: E402

OUT = pathlib.Path(__file__).resolve().parents[1] / "tests" / "snapshots" / "schema.json"


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        engine = create_engine(f"sqlite:///{tmp}/snap.db")
        Base.metadata.create_all(engine)
        snapshot = describe(engine)
        engine.dispose()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1, sort_keys=True) + "\n")
    print(f"wrote {OUT.relative_to(pathlib.Path.cwd())}: {len(snapshot['tables'])} tables")


if __name__ == "__main__":
    main()
