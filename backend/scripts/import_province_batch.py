#!/usr/bin/env python3
"""省考试院官方投档表批量落库（P3 投档表官方化）。

复用已验证的机制，不重造：
- ``services/province_admission_pdf`` —— 官方 PDF/ZIP 解析 + 水印清洗；
- ``services/school_lines.import_official_table`` —— 强校验 / 幂等 upsert / 溯源台账 / 原件留档。

用法::

    cd backend
    # 1) 先看仓库自带的官方源清单
    python scripts/import_province_batch.py --list

    # 2) 下载 + 预览（不写库）
    python scripts/import_province_batch.py --all --dry-run

    # 3) 确认后落库（逐省隔离，单省失败不阻断其它省）
    python scripts/import_province_batch.py --all --commit

    # 指定单个源
    python scripts/import_province_batch.py --source gd_2024 --commit

官方源清单在 ``data/province_admission_sources.json``：每条含 id / 省份 / 年份 /
公告页 source_url / 原件 URL / 文件名提示 / 科类。缺可点公告页的源一律不收。
下载字节按 sha256 留档进 ``data/official/archive/``，与手动上传同一入口。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from rank_sync.common import http_get, sha256  # noqa: E402
from services import province_admission_pdf as PAP  # noqa: E402
from services import school_lines as SL  # noqa: E402

SOURCES_FILE = BACKEND / "data" / "province_admission_sources.json"


def _load_sources() -> list[dict]:
    if not SOURCES_FILE.is_file():
        return []
    doc = json.loads(SOURCES_FILE.read_text(encoding="utf-8"))
    return list(doc.get("sources") or [])


def _print_report(name: str, subject: str, report: dict) -> None:
    mode = "预览" if report.get("dry_run") else "落库"
    print(
        f"  [{name}/{subject}] {mode}: 解析 {report.get('parsed', 0)} → "
        f"接受 {report.get('accepted', 0)} / 拒收 {report.get('rejected', 0)}，"
        f"新增 {report.get('inserted', 0)} / 更新 {report.get('updated', 0)}"
    )
    if report.get("provenance_warnings"):
        print(f"      注意：{report['provenance_warnings']} 行来源域名需人工复核")
    cross = report.get("cross_check") or {}
    if cross.get("warnings"):
        print(f"      注意：{cross['warnings']} 行位次与一分一段偏差超阈值，已留痕")


def run_source(src: dict, args) -> dict:
    """下载单个官方源 → 解析 → 分科类落库。返回汇总。"""
    sid = src.get("id", "?")
    province, year = src.get("province", ""), int(src.get("year") or 0)
    source_url, org = src.get("source_url", ""), src.get("source_org", "")
    original_url = src.get("original_url") or source_url
    batch = src.get("batch") or "本科批"
    out = {"id": sid, "province": province, "year": year, "ok": False, "subjects": {}, "error": ""}

    if not source_url.startswith(("http://", "https://")):
        out["error"] = "缺可点官方公告页 source_url"
        return out
    if not province or not (2000 <= year <= 2100):
        out["error"] = f"省份/年份非法：{province}/{year}"
        return out

    try:
        raw = http_get(original_url, timeout=180)
    except Exception as exc:  # noqa: BLE001 - 单源失败隔离
        out["error"] = f"下载失败 {type(exc).__name__}: {exc}"
        return out
    digest = sha256(raw)
    out["sha256"] = digest

    parsed = PAP.parse_zip(
        raw,
        year=year,
        province=province,
        source_url=source_url,
        source_org=org,
        batch=batch,
        subjects=src.get("subjects") or None,
    )
    if not parsed.get("ok"):
        out["error"] = parsed.get("error", "官方投档表解析失败")
        return out

    any_ok = False
    for subject, pres in parsed["by_subject"].items():
        if not pres.get("ok"):
            out["subjects"][subject] = {"ok": False, "error": "无有效行"}
            continue
        json_bytes = PAP.to_import_json(
            pres["rows"],
            province=province,
            year=year,
            subject=subject,
            batch=batch,
            source_url=source_url,
            source_org=org,
        )
        filename = f"{province}_{year}_{subject}_投档表.json"
        report = SL.import_official_table(
            json_bytes,
            filename,
            defaults={},
            dry_run=not args.commit,
            operator=f"batch:{sid}",
            register=args.commit,
        )
        out["subjects"][subject] = report
        _print_report(sid, subject, report)
        if report.get("ok") and (report.get("accepted", 0) > 0):
            any_ok = True
    out["ok"] = any_ok
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="省考试院官方投档表批量落库（P3）")
    ap.add_argument("--list", action="store_true", help="列出官方源清单")
    ap.add_argument("--all", action="store_true", help="处理全部启用的源")
    ap.add_argument("--source", action="append", default=[], help="按 id 指定源，可重复")
    ap.add_argument("--dry-run", action="store_true", help="只预览，不写库")
    ap.add_argument("--commit", action="store_true", help="真正写库")
    args = ap.parse_args()

    sources = _load_sources()
    if args.list:
        print(f"官方投档表源清单：{len(sources)} 条（{SOURCES_FILE.relative_to(BACKEND)}）")
        for s in sources:
            mark = "启用" if s.get("enabled", True) else "停用"
            print(
                f"  {s.get('id'):<16} {s.get('province')} {s.get('year')} "
                f"{s.get('batch', '')} [{mark}]  {s.get('source_url', '')}"
            )
        return 0

    if not args.all and not args.source:
        ap.print_help()
        return 2
    picked = [
        s for s in sources if s.get("enabled", True) and (args.all or s.get("id") in args.source)
    ]
    if not picked:
        print("没有匹配到启用的源", file=sys.stderr)
        return 1
    print(f"处理 {len(picked)} 个官方源（commit={'是' if args.commit else '否，仅预览'}）")

    ok_count = 0
    for src in picked:
        print(f"\n=== {src.get('id')} {src.get('province')} {src.get('year')} ===")
        try:
            rep = run_source(src, args)
        except Exception as exc:  # noqa: BLE001 - 顶层再兜一层，批次不中断
            print(f"  源级异常：{type(exc).__name__}: {exc}", file=sys.stderr)
            continue
        if rep.get("error"):
            print(f"  跳过：{rep['error']}")
        if rep.get("ok"):
            ok_count += 1

    print(f"\n== 汇总：{ok_count}/{len(picked)} 个源成功 ==")
    if not args.commit:
        print("预览模式未写库；确认后加 --commit 重新执行")
    return 0 if ok_count else 1


if __name__ == "__main__":
    raise SystemExit(main())
