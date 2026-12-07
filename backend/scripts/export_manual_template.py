"""U1：导出一分一段人工转录模板 CSV（供运营逐行填写，不 OCR）。

从 rank_sync.overview() 找出 2026 未覆盖、且 KNOWN_GAPS 明确登记的省份，
每省一个 CSV 模板（放 data/rank_tables/manual/<year>/<省>.csv），
列头：subject,score,segment,cumulative,official_url。
official_url 从缺口登记文本里的可点链接或考试院首页提取，供人工核验。

用法：
    python scripts/export_manual_template.py 2026          # 默认 2026
    python scripts/export_manual_template.py 2026 --list   # 只列缺口省，不写文件
"""

from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

ROOT = Path(__file__).resolve().parents[1]
MANUAL_DIR = ROOT / "data" / "rank_tables" / "manual"
URL_RE = re.compile(r"https?://[^\s，,）)]+")


def gap_provinces(year: int) -> list[dict]:
    import rank_sync

    out = []
    for p in rank_sync.overview()["provinces"]:
        covered = {int(y) for y in (p.get("covered") or {})}
        gaps = p.get("known_gaps") or {}
        if year not in covered:
            text = str(gaps.get(year, ""))
            m = URL_RE.search(text)
            out.append(
                {
                    "province": p["province"],
                    "reason": text[:300],
                    "official_url": m.group(0) if m else (p.get("site") or ""),
                    "subjects": p.get("subjects") or [],
                }
            )
    return out


def export(year: int, only: list[str] | None = None) -> list[dict]:
    exported = []
    for g in gap_provinces(year):
        if only and g["province"] not in only:
            continue
        d = MANUAL_DIR / str(year)
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{g['province']}.csv"
        if not path.exists():
            with open(path, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["subject", "score", "segment", "cumulative", "official_url"])
                w.writerow([(g["subjects"] or ["综合"])[0], "", "", "", g["official_url"]])
        exported.append({**g, "file": str(path)})
    return exported


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="U1 一分一段人工转录模板导出")
    ap.add_argument("year", type=int, nargs="?", default=2026)
    ap.add_argument("--only", help="仅导出指定省份（逗号分隔）")
    ap.add_argument("--list", action="store_true", help="只列缺口省，不写文件")
    args = ap.parse_args(argv)
    only = [x.strip() for x in args.only.split(",")] if args.only else None
    if args.list:
        for g in gap_provinces(args.year):
            print(f"{g['province']}: {g['reason'][:80]} | {g['official_url']}")
        return 0
    rows = export(args.year, only)
    print(f"{args.year} 年缺口省 {len(rows)} 个，模板目录：{MANUAL_DIR / str(args.year)}")
    for r in rows:
        print(f"  {r['province']} -> {Path(r['file']).name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
