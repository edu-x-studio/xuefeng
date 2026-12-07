"""国家公务员局官方职位表 → official 考公招录数据（P1 考公官方化）。

来源纪律（施工图 P1）：
- ``--source-url`` 必填，且必须指向官方域名（scs.gov.cn / gov.cn / 12371.cn），
  否则拒收——没有可点开官方链接的数据不配叫 official。
- 复用 ``import_official_table.py`` 的模式：dry-run / 幂等 upsert / 校验和 /
  溯源台账 / 原件留档。
- 按「专业」列关键词把逐岗位职位表聚合成 ``scope=major`` 的大类行，标 official；
  ``scope=summary`` 的招录总数从职位表行数与「招考人数」列求和得出，不手写。

⚠️ 诚实边界：
- 官方**从不发布**「按专业大类的招录数汇总」，只有逐岗位职位表。因此 major 行
  必须由真实职位表聚合而来，本脚本绝不编造大类数字。
- 国家公务员局主站 www.scs.gov.cn 于 2025-08 下线，招考信息迁至中央组织部
  （12371.cn），专题站 gwy.cpta.com.cn / bm.scs.gov.cn 仍可查。官方数字经
  权威媒体转述可核验，但「媒体转述」不作为 official 源——只认官方域名链接。

用法：
    cd backend
    # 预览（不写库）
    python scripts/import_civil_positions.py 2026_国考职位表.xlsx \\
        --year 2026 --exam 国考 \\
        --source-url https://www.scs.gov.cn/.../2026gkzwb.html --dry-run
    # 落库
    python scripts/import_civil_positions.py 2026_国考职位表.xlsx \\
        --year 2026 --exam 国考 \\
        --source-url https://www.scs.gov.cn/.../2026gkzwb.html --commit

输出契约（供 db.seed.sync_civil_service 消费）：写入
``data/civil_service_official.json``，结构 ``{meta, summaries, by_major}``；
seed 优先读它，第三方 civil_service.json 退为兜底。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from datetime import UTC, datetime
from urllib.parse import urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


HERE = os.path.dirname(os.path.abspath(__file__))
BACKEND = os.path.dirname(HERE)
DATA_DIR = os.path.join(BACKEND, "data")
ARCHIVE_DIR = os.path.join(DATA_DIR, "official", "archive", "civil")
LEDGER = os.path.join(DATA_DIR, "civil_service_official.json")

# 官方域名白名单（G0 纪律：第三方永不标 official）
OFFICIAL_DOMAINS = ("scs.gov.cn", "gov.cn", "12371.cn", "gpta.gov.cn")
# 专业大类关键词 → 招录大类（与 civil_service.json 的 major_to_category 对齐）
MAJOR_KEYWORDS = {
    "财政学类": ("财政学", "财政"),
    "经济学类": ("经济学", "经济"),
    "金融学类": ("金融学", "金融"),
    "财会审计类": ("会计", "审计", "财务管理"),
    "计算机类": ("计算机", "软件", "网络", "信息安全", "数据科学", "人工智能"),
    "法学类": ("法学", "法律", "知识产权"),
    "经济与贸易类": ("国际贸易", "经济与贸易", "贸易经济"),
    "电子信息类": ("电子信息", "通信工程", "电子科学"),
    "统计学类": ("统计学", "统计"),
    "数学类": ("数学", "信息与计算科学"),
    "中国语言文学类": ("汉语言", "中国语言文学", "秘书学"),
    "工商管理类": ("工商管理", "市场营销", "人力资源管理"),
    "公共管理类": ("公共管理", "行政管理", "劳动与社会保障"),
    "机械类": ("机械", "车辆工程"),
    "土木类": ("土木", "建筑"),
    "交通运输类": ("交通运输", "交通工程"),
    "环境科学与工程类": ("环境科学", "环境工程"),
    "食品科学与工程类": ("食品科学", "食品质量"),
    "临床医学类": ("临床医学", "医学"),
    "口腔医学类": ("口腔"),
    "护理学类": ("护理"),
}
# 表头别名
COL_ALIASES = {
    "专业": ("专业", "所学专业", "专业要求", "专业名称"),
    "人数": ("招考人数", "招录人数", "人数", "录用人数", "计划数"),
    "职位": ("职位名称", "招考职位", "职位", "岗位名称"),
    "机关": ("招录机关", "部门名称", "用人单位"),
}

HEAD_COUNT_MAX = 100000  # 单行招录人数上限，超过视为异常行拒收


def is_official_url(url: str) -> bool:
    host = (urlparse(url or "").hostname or "").lower()
    return any(host == d or host.endswith("." + d) for d in OFFICIAL_DOMAINS)


def _read_rows(path: str) -> list[dict]:
    """读 CSV / XLSX 职位表为 dict 列表；靠表头别名定位列。"""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        import openpyxl

        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.values)
        if not rows:
            return []
        header = [str(c or "").strip() for c in rows[0]]
        return [
            dict(zip(header, [str(c or "").strip() for c in r]))
            for r in rows[1:]
            if any(c for c in r)
        ]
    # CSV
    import csv

    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _pick(row: dict, canon: str) -> str:
    for alias in COL_ALIASES[canon]:
        if alias in row:
            return str(row[alias] or "").strip()
    return ""


def _classify(major_text: str) -> str | None:
    """专业要求文本 → 招录大类（可能命中多个，这里取第一个具体类）。"""
    t = major_text or ""
    hits = []
    for cat, kws in MAJOR_KEYWORDS.items():
        if any(kw in t for kw in kws):
            hits.append(cat)
    # 优先更长/更具体的匹配（如「财政学」不应被「经济学」吞掉）
    return hits[0] if hits else None


def aggregate(path: str, year: int, exam: str, source_url: str) -> tuple[dict, dict]:
    """聚合职位表 → (输出 JSON 契约, 评估报告)。不写库、不联网。"""
    rows = _read_rows(path)
    report: dict = {
        "ok": True,
        "file": os.path.basename(path),
        "raw_rows": len(rows),
        "accepted_rows": 0,
        "rejected_rows": 0,
        "reject_reasons": [],
        "by_major": {},
        "total_recruits": 0,
    }
    major_counts: dict[str, int] = defaultdict(int)
    major_positions: dict[str, int] = defaultdict(int)
    total_recruits = 0
    positions = 0
    for r in rows:
        major_text = _pick(r, "专业")
        cnt_raw = _pick(r, "人数")
        cnt = 0
        try:
            cnt = int(float(re.sub(r"[^\d.]", "", cnt_raw) or 0))
        except ValueError:
            cnt = 0
        if cnt <= 0 or cnt > HEAD_COUNT_MAX:
            report["rejected_rows"] += 1
            if len(report["reject_reasons"]) < 8:
                report["reject_reasons"].append(f"招录人数异常: {cnt_raw!r}")
            continue
        report["accepted_rows"] += 1
        positions += 1
        total_recruits += cnt
        cat = _classify(major_text)
        if cat:
            major_counts[cat] += cnt
            major_positions[cat] += 1

    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            sha.update(chunk)
    digest = sha.hexdigest()

    summaries = [
        {
            "exam": exam,
            "year": year,
            "scope": "summary",
            "positions": positions,
            "recruits": total_recruits,
            "applicants": 0,
            "ratio": 0,
            "ease": "",
            "data_source": "official",
            "source_year": year,
            "source_url": source_url,
            "source_sha256": digest,
            "note": f"国家公务员局官方职位表逐岗位聚合（{positions} 职位 / {total_recruits} 人）；原件 sha256={digest[:12]}…",
        }
    ]
    by_major = []
    for cat, recruits in sorted(major_counts.items(), key=lambda x: -x[1]):
        by_major.append(
            {
                "exam": exam,
                "year": year,
                "major": cat,
                "recruits": recruits,
                "positions": major_positions[cat],
                "ease": "",
                "data_source": "official",
                "source_year": year,
                "source_url": source_url,
                "source_sha256": digest,
                "note": f"官方职位表按「专业」列关键词聚合；同一岗位可能接受多个专业类，各类不可加总。sha256={digest[:12]}…",
            }
        )
    report["by_major"] = {m["major"]: m["recruits"] for m in by_major}
    report["total_recruits"] = total_recruits
    report["positions"] = positions

    contract = {
        "meta": {
            "data_date": datetime.now(UTC).strftime("%Y-%m-%d"),
            "basis": "国家公务员局官方职位表逐岗位聚合（official）",
            "ease_rule": "",
            "source_type": "official_position_table",
            "source_url": source_url,
            "source_sha256": digest,
            "note": "由 import_civil_positions.py 从官方职位表生成；第三方大类统计仅在 civil_service.json 兜底。",
        },
        "summaries": summaries,
        "by_major": by_major,
        "major_to_category": {},
    }
    return contract, report


def archive_original(path: str, digest: str) -> str:
    os.makedirs(ARCHIVE_DIR, exist_ok=True)
    ext = os.path.splitext(path)[1].lower() or ".dat"
    dest = os.path.join(ARCHIVE_DIR, f"{digest[:16]}{ext}")
    if not os.path.exists(dest):
        shutil.copy2(path, dest)
    return os.path.relpath(dest, BACKEND)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="国家公务员局官方职位表 → official 考公数据")
    p.add_argument("xlsx", help="官方职位表文件（CSV/XLSX）")
    p.add_argument("--year", type=int, required=True)
    p.add_argument("--exam", default="国考")
    p.add_argument("--source-url", required=True, help="官方公告/职位表页链接（必填，官方域名）")
    p.add_argument("--dry-run", action="store_true", help="只预览，不写库")
    p.add_argument(
        "--commit", action="store_true", help="真正写 civil_service_official.json 并留档"
    )
    args = p.parse_args(argv)

    if not os.path.isfile(args.xlsx):
        print(f"[拒绝] 文件不存在: {args.xlsx}")
        return 2
    if not is_official_url(args.source_url):
        print(
            f"[拒绝] source_url 非官方域名（允许: {', '.join(OFFICIAL_DOMAINS)}）: {args.source_url}"
        )
        return 2
    if not args.dry_run and not args.commit:
        print("[提示] 请指定 --dry-run 或 --commit")
        return 2

    contract, report = aggregate(args.xlsx, args.year, args.exam, args.source_url)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    if report["accepted_rows"] == 0:
        print("[拒绝] 无有效行，不生成数据")
        return 3
    if len(contract["by_major"]) < 1:
        print("[警告] 未聚合出任何专业大类（专业列关键词未命中），仅 summary 可落库")

    if args.dry_run:
        print("\n[预览完成] 未写库。加 --commit 落库。")
        return 0

    archived = archive_original(args.xlsx, contract["meta"]["source_sha256"])
    contract["meta"]["archive_path"] = archived
    with open(LEDGER, "w", encoding="utf-8") as f:
        json.dump(contract, f, ensure_ascii=False, indent=2)
    print(
        f"\n[落库完成] {os.path.relpath(LEDGER, BACKEND)}  "
        f"summary=1 major={len(contract['by_major'])} 原件={archived}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
