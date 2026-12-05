#!/usr/bin/env python3
"""清理测试遗留的临时目录（.bk_tmp）与 __pycache__。

背景
----
沙箱/部分环境下 pytest 的默认临时根目录不可写，测试改用项目内的
``backend/tests/.bk_tmp/``（见 .gitignore）。每次测试都会新建一批子目录，
长期运行后该目录膨胀（实测曾达 39MB），且 __pycache__ 也持续累积。
本脚本用纯标准库实现，不依赖 pytest / 项目虚拟环境，可用系统 Python 直接跑。

用法
----
    python scripts/clean_test_tmp.py                 # 清理 7 天前的临时目录
    python scripts/clean_test_tmp.py --keep-days 0   # 清理所有临时目录
    python scripts/clean_test_tmp.py --dry-run       # 只列出将删除的内容，不删
    python scripts/clean_test_tmp.py --include-pycache  # 同时清理 __pycache__

安全约束
--------
- 只删除 backend/tests/.bk_tmp/ 与 __pycache__ 内的内容，不碰 tests/*.py；
- 默认保留最近 keep-days 天内修改过的目录，避免删掉正在用的测试产物；
- 删除前打印清单，--dry-run 可先行核对。
"""
from __future__ import annotations

import argparse
import shutil
import time
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
TEST_TMP = BACKEND / "tests" / ".bk_tmp"
BK_TMP = BACKEND / ".bk_tmp"


def collect(targets: list[Path], keep_seconds: int) -> list[Path]:
    now = time.time()
    victims: list[Path] = []
    for root in targets:
        if not root.exists():
            continue
        for child in root.iterdir():
            try:
                age = now - child.stat().st_mtime
            except OSError:
                continue
            if age >= keep_seconds:
                victims.append(child)
    return sorted(victims)


def main() -> None:
    ap = argparse.ArgumentParser(description="清理测试临时目录与 __pycache__")
    ap.add_argument("--keep-days", type=int, default=7,
                    help="保留最近 N 天修改过的目录（默认 7，0 表示全删）")
    ap.add_argument("--dry-run", action="store_true", help="只列出不删除")
    ap.add_argument("--include-pycache", action="store_true", help="同时清理 __pycache__")
    args = ap.parse_args()

    targets = [TEST_TMP, BK_TMP]
    if args.include_pycache:
        targets += [p for p in BACKEND.rglob("__pycache__") if p.is_dir()]

    victims = collect(targets, args.keep_days * 86400)
    if not victims:
        print("没有需要清理的目录。")
        return

    freed = sum(
        sum(f.stat().st_size for f in p.rglob("*") if f.is_file())
        for p in victims
    )
    print(f"待清理 {len(victims)} 项，约 {freed / 1024 / 1024:.1f} MB：")
    for p in victims:
        print(f"  - {p.relative_to(BACKEND)}")

    if args.dry_run:
        print("[dry-run] 未删除。")
        return

    for p in victims:
        try:
            if p.is_dir():
                shutil.rmtree(p)
            else:
                p.unlink()
        except OSError as e:
            print(f"  ! 删除失败 {p.name}: {e}")
    print(f"完成，释放约 {freed / 1024 / 1024:.1f} MB。")


if __name__ == "__main__":
    main()
