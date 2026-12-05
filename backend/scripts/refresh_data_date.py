"""受控刷新「数据版本日期」+ 追加变更日志（DATA_DATE 闭环 / C1+C2）。

纪律：
  · DATA_DATE 是「内容口径版本日期」，不是抓取时间、也不是用户点同步的时间。
  · 只在维护者确认数据口径确有变更后，显式运行本脚本刷新；抓取脚本不得自动改。
  · 两份 content.json（shared/ 与 frontend/src/shared/）必须同步更新，避免前后端口径不一致。
  · 每次刷新追加一条 CHANGELOG，记录日期、生效年份、理由，可追溯。

用法：
  cd backend
  python scripts/refresh_data_date.py --reason "补齐2026一分一段表12省"          # 刷新为今天
  python scripts/refresh_data_date.py --date 2026-12-05 --reason "..."           # 指定日期
  python scripts/refresh_data_date.py --reason "..." --dry-run                    # 只预览
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONTENT_FILES = [
    os.path.join(ROOT, "shared", "content.json"),
    os.path.join(ROOT, "frontend", "src", "shared", "content.json"),
]
CHANGELOG = os.path.join(ROOT, "backend", "data", "CHANGELOG.md")


def _active_year() -> int:
    sys.path.insert(0, os.path.join(ROOT, "backend"))
    from services import data_versions as DV
    return DV.active_year("admission")


def _append_changelog(new_date: str, old_date: str, year: int, reason: str) -> None:
    os.makedirs(os.path.dirname(CHANGELOG), exist_ok=True)
    existing = ""
    if os.path.exists(CHANGELOG):
        with open(CHANGELOG, "r", encoding="utf-8") as f:
            existing = f.read()
    header = "# 数据变更日志\n\n> 由 `scripts/refresh_data_date.py` 追加；记录数据口径版本（DATA_DATE）的每次变更。\n"
    if not existing:
        existing = header
    entry = (
        f"\n## {new_date}\n\n"
        f"- 生效录取年份：{year}\n"
        f"- 数据版本日期：{old_date or '（空）'} → {new_date}\n"
        f"- 变更说明：{reason}\n"
    )
    with open(CHANGELOG, "w", encoding="utf-8") as f:
        f.write(existing.rstrip() + "\n" + entry)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="目标日期 YYYY-MM-DD，默认今天")
    ap.add_argument("--reason", required=True, help="变更说明（必填，写入 CHANGELOG）")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    target = args.date or date.today().isoformat()
    try:
        datetime.strptime(target, "%Y-%m-%d")
    except ValueError:
        print(f"非法日期：{target}")
        return 1

    year = _active_year()
    plans = []
    for path in CONTENT_FILES:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        old = data.get("DATA_DATE", "")
        plans.append((path, old, target))

    mode = "预览（未写入）" if args.dry_run else "已刷新"
    print(f"== {mode} ==  数据版本日期 → {target}  生效年份 {year}")
    for path, old, new in plans:
        print(f"  {os.path.relpath(path, ROOT)}: {old or '（空）'} → {new}")

    if args.dry_run:
        print(f"\n[预览] 将追加 CHANGELOG：{os.path.relpath(CHANGELOG, ROOT)}")
        print(f"  变更说明：{args.reason}")
        return 0

    for path, _, new in plans:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        # 保持原有键顺序，仅替换值
        data["DATA_DATE"] = new
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")

    old_date = plans[0][1]
    _append_changelog(target, old_date, year, args.reason)
    print(f"\n已追加变更日志：{os.path.relpath(CHANGELOG, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
